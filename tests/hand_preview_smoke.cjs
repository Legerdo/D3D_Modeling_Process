"use strict";
// 등록된 브라우저에서 실제 승인 사본의 변형 행렬과 업로드된 위치 버퍼를 읽는다.
const [engine, browserPath, room] = process.argv.slice(2);
const {chromium} = require(require("path").join(engine,"node_modules/playwright-core"));
const {pathToFileURL} = require("node:url");
const assert = require("node:assert/strict");
async function check(){
    const browser=await chromium.launch({headless:true,executablePath:browserPath,args:["--enable-webgl"]});
    try{
        const page=await browser.newPage({viewport:{width:1180,height:810}});
        const errors=[];
        page.on("pageerror",e=>errors.push(e.message));
        await page.route(/^https?:/,route=>route.abort());
        await page.goto(pathToFileURL(room).href+"#hands");
        await page.waitForFunction(()=>window.ready===true,null,{timeout:30000});
        assert.equal(await page.locator("#handTab").getAttribute("aria-pressed"),"true");
        const report=await page.evaluate(()=>{
            const summary={asset:meta.asset,held:hand.data.held,poses:{}};
            const advanced=!!$("slider");
            const at=i=>{if(advanced){seek(i);draw()}else seekFrame(i)};
            const clean=a=>a.every(Number.isFinite);
            function gpu(piece){
                const vertices=new Float32Array(piece.xyz.data.length);
                gl.bindBuffer(gl.ARRAY_BUFFER,piece.xyz.gpu);
                gl.getBufferSubData(gl.ARRAY_BUFFER,0,vertices);
                return vertices;
            }
            pickClip("",false);
            if(advanced){pose(null,true);syncSkin();}
            const rest=vertexPose.slice();
            enterHand();
            const layer={worn:true,base:false};
            if(showPiece(layer,"worn")||!showPiece({base:true},"worn")||!showPiece(palm().piece,"worn"))
                throw Error("손 확대에서 착장 가림 또는 손 피부 누락");
            for(const [s,panel] of Object.entries(hand.data.sides)){
                hand.side=s;
                const piece=panel.piece;
                const neutral=piece.xyz.out||piece.xyz.data;
                for(const [name,clip] of Object.entries(panel.clips)){
                    chooseGesture(name);
                    at(0);
                    const start=clip.prop?vertexPose.slice():rest;
                    let moved=0,residual=0,returnError=0;
                    for(let i=0;i<=24;i++){
                        at(i);
                        if(!clean(vertexPose))throw Error("유효하지 않은 회전");
                        const pts=gpu(piece),idx=poseIndex();
                        if(idx!==i)throw Error("시간과 표본 불일치");
                        const delta=clip.offsets[i];
                        clip.ids.forEach((id,n)=>{
                            for(let j=0;j<3;j++){
                                const v=pts[id*3+j]-neutral[id*3+j];
                                residual=Math.max(residual,Math.abs(v-delta[n*3+j]));
                            }
                        });
                        moved=Math.max(moved,vertexPose.reduce((d,v,k)=>Math.max(d,Math.abs(start[k]-v)),0));
                    }
                    at(60);
                    const pts=gpu(piece);
                    for(let j=0;j<pts.length;j++)returnError=Math.max(returnError,Math.abs(pts[j]-neutral[j]));
                    returnError=Math.max(returnError,vertexPose.reduce((d,v,k)=>Math.max(d,Math.abs(start[k]-v)),0));
                    if(!(moved>.01&&residual<1e-6&&returnError<1e-6&&gl.getError()===gl.NO_ERROR))
                        throw Error("손 피부·회전·복귀 오류 "+name);
                    summary.poses[s+"_"+name]={samples:clip.frames.length,raw:clip.raw,
                        unresolved:clip.unresolved,gap_mm:clip.gap,area:clip.area,correction_mm:clip.mm,
                        prop:clip.prop,object_crossings:clip.conflict,nearest_mm:clip.nearest,
                        gpu_error_m:residual,return_error:returnError};
                }
            }
            return summary;
        });
        if(await page.locator("#gripTab").isVisible()){
            await page.locator("#gripTab").click();
            for(const k of await page.locator("[data-gesture]:visible").all()){
                await k.click();
                await page.locator("#objectToggle").click();
                assert.equal(await page.locator("#objectToggle").getAttribute("aria-pressed"),"true");
                await page.locator("#objectToggle").click();
            }
        }
        await page.locator("#handTab").click();
        await page.locator('[data-hand="l"]').click();
        // 주먹이 보류된 리그에서는 보류 사실을 보존하고 실제로 열린 다른 자세의 복귀를 대조한다.
        const fist=page.locator('[data-gesture="Fist"]');
        if(await fist.isVisible())await fist.click();
        else{
            assert(report.held.includes("주먹"),"보류 없이 주먹 누락");
            await page.locator('[data-gesture]:visible').first().click();
        }
        await page.locator("#bones").click();
        await page.locator("#play").click();
        await page.waitForFunction(()=>+(document.querySelector("#slider")||document.querySelector("#frame")).value>26);
        await page.locator("#play").click();
        await page.locator("#bodyTab").click();
        assert(await page.evaluate(()=>parts.every(p=>showPiece(p,"worn")===p.worn)));
        await page.locator('[data-clip="Walk"]').click();
        await page.waitForFunction(()=>+(document.querySelector("#slider")||document.querySelector("#frame")).value>0);
        assert.equal(await page.evaluate(()=>hand.active||!!hand.edited),false);
        assert.deepEqual(errors,[]);
        console.log(JSON.stringify(report));
    }finally{await browser.close();}
}
check().catch(e=>{console.error(e);process.exitCode=1;});
