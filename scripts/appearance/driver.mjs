// 로컬에서만 실행한다. 브라우저는 네트워크 대신 허용된 메모리 응답만 읽는다.
import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
const request = JSON.parse(fs.readFileSync(0, 'utf8'));
const local = createRequire(path.join(request.engine, 'package.json'));
const {chromium} = local('playwright-core');
const sdk = path.dirname(local.resolve('@khronosgroup/gltf-viewer'));
const math = path.join(request.engine,'node_modules','gl-matrix','esm');
const origin = 'https://d3d.invalid';
const options = { exposure:1, iblIntensity:1.0, useIBL:true, usePunctual:false,
    renderEnvironmentMap:false, clearColor:[0.10,0.127,0.16,1], internalMSAA:4, morphing:true, skinning:true };
const bytes = request.asset ? fs.readFileSync(request.asset) : null;
// 브라우저 제어 채널에서 큰 응답 하나가 인코딩 중 끊기는 것을 피한다.
const partSize = 8 * 1024 * 1024;
const sha = b=>createHash('sha256').update(b).digest('hex');
if(bytes && sha(bytes)!==request.hash) throw new Error('GLB SHA-256');
const args=['--disable-background-networking','--disable-extensions','--disable-sync','--enable-webgl'];
if(request.backend!=='default') args.push('--use-angle='+request.backend);
if(request.backend==='swiftshader') args.push('--enable-unsafe-swiftshader');
const browser=await chromium.launch({executablePath:request.browser,headless:true,args,timeout:30000});
try {
    const session=await browser.newBrowserCDPSession();
    const gpu=(await session.send('SystemInfo.getInfo')).gpu;
    const context=await browser.newContext({serviceWorkers:'block',deviceScaleFactor:1});
    const page=await context.newPage();
    const errors=[], warnings=[];
    page.on('pageerror',e=>errors.push(String(e)));
    page.on('console',m=>{
        if (m.type()==='error') errors.push(m.text().slice(0,260));
        if (m.type()==='warning') warnings.push(m.text().slice(0,260));
    });
    await context.route('**/*',async route=>{
        const u=new URL(route.request().url());
        const r=(contentType,body)=>route.fulfill({status:200,contentType,body});
        if (u.origin===origin) {
            if(u.pathname==='/')return r('text/html','<!doctype html><link rel="icon" href="data:,"><script type="importmap">{"imports":{"gl-matrix":"/math/index.js"}}</script><canvas id="stage"></canvas>');
            if(u.pathname==='/renderer.js')return r('text/javascript',fs.readFileSync(path.join(sdk,'gltf-viewer.module.js')));
            if(/^\/math\/[a-z0-9_-]+\.js$/i.test(u.pathname))return r('text/javascript',fs.readFileSync(path.join(math,path.basename(u.pathname))));
            if(bytes && /^\/asset\.glb\/(0|[1-9]\d*)$/.test(u.pathname) && !u.search) {
                const start=Number(u.pathname.slice('/asset.glb/'.length))*partSize;
                if(Number.isSafeInteger(start) && start<bytes.length)
                    return r('application/octet-stream',bytes.subarray(start,start+partSize));
            }
            if(u.pathname==='/studio.hdr')return r('application/octet-stream',fs.readFileSync(path.join(request.engine,'studio.hdr')));
            if(u.pathname==='/lut.png')return r('image/png',fs.readFileSync(path.join(request.engine,'lut.png')));
            if(u.pathname==='/libs/mikktspace_bg.wasm')return r('application/wasm',fs.readFileSync(path.join(sdk,'libs','mikktspace_bg.wasm')));
        }
        errors.push('blocked resource '+u.origin);
        await route.abort();
    });
    await page.goto(origin+'/');
    const webgl=await page.evaluate(async ({options,size})=>{
        const canvas=document.getElementById('stage');
        canvas.width=canvas.height=size;
        const gl=canvas.getContext('webgl2',{alpha:false,antialias:true,preserveDrawingBuffer:true});
        if (!gl)throw new Error('WebGL 2 is unavailable');
        const mod=await import('/renderer.js');
        const view=new mod.GltfView(gl), state=view.createState();
        const loader=new mod.ResourceLoader(view,'./libs/');
        Object.assign(state.renderingParameters,options);
        state.renderingParameters.enabledExtensions.KHR_node_visibility=true;
        state.animationIndices=[];
        state.animationTimer.setFixedTime(0);
        const ext=gl.getExtension('WEBGL_debug_renderer_info');
        const renderer=gl.getParameter(ext?ext.UNMASKED_RENDERER_WEBGL:gl.RENDERER);
        globalThis.d3d={gl,canvas,view,state,loader,debug:mod.GltfState.DebugOutput};
        return {renderer,vendor:gl.getParameter(ext?ext.UNMASKED_VENDOR_WEBGL:gl.VENDOR),
            software:/swiftshader|llvmpipe|software|warp/i.test(renderer),
            output:gl.drawingBufferColorSpace??'unknown',shadow:'none',light:'studio.hdr · +Y(90-yaw)',
            version:gl.getParameter(gl.VERSION),maxTextureSize:gl.getParameter(gl.MAX_TEXTURE_SIZE),
            maxArrayLayers:gl.getParameter(gl.MAX_ARRAY_TEXTURE_LAYERS),msaa:gl.getParameter(gl.SAMPLES),
            tone:state.renderingParameters.toneMap,antialias:gl.getContextAttributes().antialias};
    },{options,size:request.size||256});
    if(request.backend!=='default'&&!webgl.renderer.toLowerCase().includes(request.backend))
        throw new Error('GL backend mismatch: '+webgl.renderer);
    const result={environment:{browser:browser.version(),node:process.version,platform:process.platform,
        devices:gpu.devices.map(d=>({vendor:d.vendorString,device:d.deviceString,driver:d.driverVersion||'unknown'})),
        webgl,options}};
    if (bytes) {
        const validator=local('gltf-validator');
        const validation=await validator.validateBytes(new Uint8Array(bytes),{uri:'asset.glb',maxIssues:10000});
        delete validation.validatedAt;
        result.validation=validation;
        result.frames=[];
        if(!validation.issues.numErrors){
            result.decoded=await page.evaluate(async({ids,length,partSize,hash})=>{
                const {loader,state}=globalThis.d3d;
                // 렌더러에 넘기기 전에 브라우저가 조립한 바이트를 원본 파일과 대조한다.
                const binary=new Uint8Array(length);
                for(let pos=0;pos<length;pos+=partSize){
                    const response=await fetch('/asset.glb/'+(pos/partSize));
                    const part=new Uint8Array(await response.arrayBuffer());
                    if(!response.ok || part.length!==Math.min(length-pos,partSize))
                        throw new Error('GLB part size at '+pos);
                    binary.set(part,pos);
                }
                const signature=await crypto.subtle.digest('SHA-256',binary);
                const received=Array.from(new Uint8Array(signature),x=>x.toString(16).padStart(2,'0')).join('');
                if(received!==hash)throw new Error('GLB browser SHA-256');
                state.gltf=await loader.loadGltf(binary.buffer,undefined,false);
                // 원본 GLB를 유지한다. 교차 배열은 로더가 복원한 연속 배열을 WebGL에 전송한다.
                // 희소 배열을 포함해 CPU 판독과 같은지 외부에서 한 번 더 대조한다.
                const decoded={};
                for (const id of ids){
                    const accessor=state.gltf.accessors[Number(id)];
                    const packed=accessor.getDeinterlacedView(state.gltf);
                    const hash=await crypto.subtle.digest('SHA-256',packed);
                    decoded[id]=Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,'0')).join('');
                    if(accessor.byteStride(state.gltf)>0){
                        accessor.typedView=packed;
                        accessor.byteStride=()=>0;
                    }
                }
                globalThis.d3d.materialDefines=state.gltf.materials.map(m=>[...m.defines]);
                state.sceneIndex=state.gltf.scene??0;
                state.environment=await loader.loadEnvironment('/studio.hdr',{lut_sheen_E_file:'/lut.png'});
                if(!state.environment)throw new Error('HDR failed');
                return decoded;
            },{ids:request.verify_accessors??[],length:bytes.length,partSize,hash:request.hash});
            for(const shot of request.shots) {
                const frame=await page.evaluate((shot)=>{
                    const {canvas,gl,view,state,debug,materialDefines}=globalThis.d3d;
                    const sc=state.gltf.scenes[state.sceneIndex];
                    const cam=state.userCamera;
                    const a=shot.yaw*Math.PI/180,b=shot.elevation*Math.PI/180;
                    const d=shot.distance_m||shot.span_m*4;
                    const pos=[Math.sin(a)*Math.cos(b),Math.sin(b),Math.cos(a)*Math.cos(b)]
                        .map((q,i)=>shot.center[i]+d*q);
                    cam.setRotation(a,-b);cam.setPosition(pos);
                    cam.type=shot.distance_m?'perspective':'orthographic';
                    Object.assign(cam.orthographic,{xmag:shot.span_m/2,ymag:shot.span_m/2,znear:0.0001,zfar:Math.max(100,d*100)});
                    Object.assign(cam.perspective,{yfov:shot.vfov*Math.PI/180,znear:shot.near_m??0.0001,zfar:Math.max(100,d*100)});
                    // 셰이더는 월드 법선을 환경 맵 공간으로 변환하므로 카메라 회전의 역을 쓴다.
                    state.renderingParameters.environmentRotation=90-shot.yaw;
                    state.renderingParameters.debugOutput=({pbr:debug.NONE,geometry:debug.shading.GEOMETRYNORMAL,
                        normal:debug.shading.WORLDSPACENORMAL,baseColor:debug.mr.BASECOLOR,roughness:debug.mr.ROUGHNESS,
                        metallic:debug.mr.METALLIC,alpha:debug.generic.ALPHA,tangent:debug.shading.TANGENTW})[shot.channel];
                    if(state.renderingParameters.debugOutput===undefined)throw new Error('unknown shader channel');
                    // 무조명 셰이더가 진단 색 출력을 우회한다. 진단에서만 조명 경로를 허용한다.
                    const unlitDebug=shot.channel!=='pbr' && shot.channel!=='baseColor';
                    state.gltf.materials.forEach((m,i)=>{
                        m.defines=unlitDebug?materialDefines[i].filter(s=>!s.startsWith('MATERIAL_UNLIT')):materialDefines[i];
                    });
                    const ids=new Set(shot.nodes);
                    // 시선 표본 뒤에는 최초 회전을 복원한다. 다음 표정이나 클립으로 넘기지 않는다.
                    const stage=globalThis.d3d;
                    if(shot.rotations&&!stage.restEyes)stage.restEyes=new Map();
                    state.gltf.nodes.forEach((n,i)=>{
                        const q=shot.rotations?.[i];
                        if(q) {
                            if(!stage.restEyes.has(i))stage.restEyes.set(i,Array.from(n.rotation));
                            for(let k=0;k<4;k++)n.rotation[k]=q[k];
                            n.animatedPropertyObjects.rotation.dirty=true;
                            n.dirtyTransform=true;
                        } else if(stage.restEyes?.has(i)){
                            const rest=stage.restEyes.get(i);
                            for(let k=0;k<4;k++)n.rotation[k]=rest[k];
                            n.animatedPropertyObjects.rotation.dirty=true;
                            n.dirtyTransform=true;
                            stage.restEyes.delete(i);
                        }
                        if(n.mesh!==undefined)n.visible=ids.has(i);
                        n.morphWeightOverrides=shot.weights?.[i];
                    });
                    state.animationIndices=shot.animation===undefined?[]:[shot.animation];
                    state.animationTimer.setFixedTime(shot.seconds??0);
                    // 최초 프레임의 버퍼 생성과 환경광 준비를 완료한 다음 같은 고정 시점에서 기록한다.
                    if(!globalThis.d3d.ready){
                        view.renderFrame(state,canvas.width,canvas.height);
                        gl.finish();
                        globalThis.d3d.ready=true;
                    }
                    view.renderFrame(state,canvas.width,canvas.height);
                    gl.finish();
                    const error=gl.getError();
                    if(gl.isContextLost()||error!==gl.NO_ERROR)throw new Error('WebGL '+error);
                    const visible=sc.gatherNodes(state.gltf,state.renderingParameters.enabledExtensions).nodes
                        .filter(n=>n.mesh!==undefined).map(n=>state.gltf.nodes.indexOf(n)).sort((a,b)=>a-b);
                    if(JSON.stringify(visible)!==JSON.stringify(shot.nodes))throw new Error('visible parts '+shot.id);
                    const replay={};
                    if(shot.animation!==undefined||shot.track)replay.actual_matrices=Object.fromEntries(
                        state.gltf.nodes.map((n,i)=>[i,Array.from(n.getRenderedWorldTransform())]));
                    if(shot.track||['motion','expression'].includes(shot.category)||shot.id==='worn_000'){
                        replay.actual_weights={};
                        state.gltf.nodes.forEach((n,i)=>{
                            if(n.mesh===undefined)return;
                            const count=state.gltf.meshes[n.mesh].primitives[0].targets.length;
                            if(count){
                                const weights=n.getWeights(state.gltf);
                                replay.actual_weights[i]=weights?.length ? Array.from(weights) : Array(count).fill(0);
                            }
                        });
                    }
                    return {data:canvas.toDataURL('image/png').split(',')[1],visible,...replay,
                        ibl_rotation:state.renderingParameters.environmentRotation,
                        view:Array.from(cam.getViewMatrix()),projection:Array.from(cam.getProjectionMatrix(1))};
                },shot);
                if(errors.length)throw new Error(errors.slice(-4).join('\n'));
                if(!/^[a-zA-Z0-9_-]+$/.test(shot.id))throw new Error('bad ID');
                const image=Buffer.from(frame.data,'base64');
                delete frame.data;
                fs.writeFileSync(path.join(request.dest,shot.id+'.png'),image,{flag:'wx'});
                result.frames.push({...frame,id:shot.id,sha256:sha(image)});
            }
        }
        result.warnings=[...new Set(warnings)].filter(s=>!s.includes('GPU stall')).slice(0,30);
    }
    if(errors.length)throw new Error(errors.slice(-4).join('\n'));
    process.stdout.write(JSON.stringify(result));
} finally {
    await browser.close();
}
