"use strict";
// 동일한 오프라인 화면에서 매 프레임을 명시적으로 평가한다. 실시간 녹화의 프레임 누락을 피한다.
const [engine, browserPath, room, encoder] = process.argv.slice(2);
const fs = require("node:fs"), path = require("node:path");
const {spawn} = require("node:child_process");
const {once} = require("node:events");
const {pathToFileURL} = require("node:url");
const {chromium} = require(path.join(engine, "node_modules/playwright-core"));

async function film(page, filename, shots) {
    if (!encoder || fs.existsSync(filename)) return;
    const child = spawn(encoder, ["-nostdin","-loglevel","error","-n","-f","image2pipe","-framerate","24",
        "-vcodec","mjpeg","-i","pipe:0","-an","-vcodec","libx264","-threads","3","-preset","fast",
        "-crf","17","-pix_fmt","yuv420p","-movflags","+faststart",filename],
        {windowsHide:true,stdio:["pipe","ignore","inherit"]});
    const done = once(child,"close");
    let fault;
    child.stdin.on("error",err=>{fault=err;});
    try {
        for (const [name,frames,yaw] of shots) {
            await page.evaluate(n=>pickClip(n,false),name);
            for(let i=0;i<frames;i++){
                const jpg=await page.evaluate(([i,angle])=>{
                    state.yaw=angle;
                    state.frame=state.frames?i%(state.frames+1):0;
                    draw();
                    const c=document.createElement("canvas");
                    c.width=960;c.height=960;
                    const g=c.getContext("2d");
                    g.fillStyle="#e9eeef";g.fillRect(0,0,960,960);
                    for(const id of ["shadow","scene","guide"])g.drawImage($(id),0,0);
                    g.fillStyle="#183e43";g.font="600 25px sans-serif";g.fillText(meta.name.replaceAll("_"," "),32,48);
                    g.font="20px sans-serif";
                    g.fillText(state.name?labels.get(state.name)+"   /   "+(bank?"리그 시범":"저장 동작"):"360°",32,921);
                    return c.toDataURL("image/jpeg",.96).split(",")[1];
                },[i,name?yaw:i*360/frames]);
                if(fault)throw fault;
                if(!child.stdin.write(Buffer.from(jpg,"base64"))) await once(child.stdin,"drain");
            }
        }
    }finally{child.stdin.end();}
    const [code]=await done;
    if(code!==0 || fs.statSync(filename).size<1000)throw Error("MP4 인코딩 실패 "+filename);
}
async function check(){
    const browser=await chromium.launch({headless:true,executablePath:browserPath,
        args:["--disable-background-networking","--disable-extensions","--enable-webgl"]});
    try{
        const p=await browser.newPage({viewport:{width:1280,height:1140}});
        const errors=[];
        p.on("pageerror",e=>errors.push(e.message));
        await p.route(/^https?:/,route=>route.abort());
        await p.goto(pathToFileURL(room).href);
        await p.waitForFunction(()=>window.ready||document.getElementById("error").textContent,null,{timeout:45000});
        await p.addStyleTag({content:"#stage{width:960px;height:960px;max-height:none}"});
        const shots=await p.evaluate(()=>{
            if(!window.ready)throw Error($("error").textContent);
            const list=[];
            for(const name of labels.keys()){
                if(!name)continue;
                pickClip(name,false);
                const first=vertexPose.slice();
                let change=0;
                for(const fraction of [.17,.4,.65,.86,1]){
                    seekFrame(Math.round(fraction*state.frames));
                    for(let i=0;i<first.length;i++)change=Math.max(change,Math.abs(first[i]-vertexPose[i]));
                }
                if(!Number.isFinite(change)||gl.getError()!==gl.NO_ERROR||state.frames<1||demo&&change<.0001)
                    throw Error("동작 재생을 확인할 수 없습니다. "+name);
                list.push([name,Math.min(144,(state.frames+1)*Math.max(1,Math.ceil(48/(state.frames+1)))),
                    {Walk:55,Run:70,SitStand:63,Hello:0,Jump:35,Shuffle:0,Yoga:15}[name]??30]);
            }
            return list;
        });
        if(!shots.length||errors.length)throw Error("동작 재생 오류 "+errors.join(", "));
        await p.evaluate(()=>{
            if(!meta.supports_hands)return;
            if(!hand.data)throw Error("손가락 점검 자료가 없습니다.");
            pickClip("",false);
            const neutral=vertexPose.slice();
            enterHand();
            for(const side of ["l","r"]){
                hand.side=side;
                for(const name of Object.keys(hand.data.titles)){
                    chooseGesture(name);
                    seekFrame(0);
                    const start=gesture().prop?vertexPose.slice():neutral;
                    let moved=0;
                    for(const t of [0,12,24,48,60]){
                        seekFrame(t);
                        const difference=vertexPose.reduce((d,v,i)=>Math.max(d,Math.abs(v-start[i])),0);
                        if(!Number.isFinite(difference)||gl.getError()!==gl.NO_ERROR)
                            throw Error("손 화면 변환 오류 "+side+" "+name);
                        if(t===24)moved=difference;
                        if((t===0||t===60)&&difference>1.e-5)throw Error("손의 시작 자세 복귀 오류 "+name);
                    }
                    if(moved<.001||gesture().unresolved.length||gesture().conflict?.length)
                        throw Error("손 자세 확인 필요 "+name);
                }
            }
            pickClip("",false);
            if(hand.edited||hand.active||vertexPose.some((v,i)=>Math.abs(v-neutral[i])>1.e-5))
                throw Error("손 보정 버퍼가 전신에 남았습니다.");
        });
        const out=path.dirname(path.dirname(room));
        await film(p,path.join(out,"movement.mp4"),shots);
        await film(p,path.join(out,"orbit.mp4"),[["",144,0]]);
        if(errors.length)throw Error(errors.join(", "));
        console.log("동작 미리보기",JSON.stringify(shots));
    }finally{await browser.close();}
}
check().catch(e=>{console.error(e);process.exitCode=1;});
