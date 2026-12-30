// 실제 검토판의 같은 GLB 채널을 8방향에서 재생한다. 화면에 표기된 프레임은 1부터 시작한다.
import path from "node:path";
import fs from "node:fs";
import {pathToFileURL} from "node:url";
import {createRequire} from "node:module";

const request=JSON.parse(fs.readFileSync(0,"utf8"));
const require=createRequire(path.join(request.engine,"package.json"));
const {chromium}=require("playwright-core");
const browser=await chromium.launch({executablePath:request.browser,headless:true,
    args:["--disable-background-networking","--disable-sync","--disable-extensions","--enable-webgl","--enable-unsafe-swiftshader"]});
try{
    const context=await browser.newContext({offline:true,viewport:{width:1344,height:892},serviceWorkers:"block",acceptDownloads:false});
    const page=await context.newPage(),errors=[];
    page.setDefaultTimeout(65000);
    page.on("pageerror",e=>errors.push(e.message));
    await page.goto(pathToFileURL(request.file).href,{waitUntil:"load"});
    await page.waitForSelector('html[data-ready=yes]');
    const loaded=await page.evaluate(async()=>{
        const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",source)),
            v=>v.toString(16).padStart(2,"0")).join("");
        if(hash!==meta.asset)throw Error("열람판에 넣은 GLB와 표시한 지문이 다릅니다.");
        return {hash,clips:Object.keys(meta.clips),axes:meta.axes.length};
    });
    if(loaded.hash!==request.sha)throw Error("검사한 자산과 다른 검토판");
    const width=170,height=240;
    const results=[];
    for(const [code,rows]of Object.entries(request.plans)){
        const batch=await page.evaluate(async({rows,width,height})=>{
            const sheet=document.createElement("canvas"),pen=sheet.getContext("2d");
            const orientations=[0,45,90,135,180,225,270,315];
            sheet.width=8*width;sheet.height=(height+39)*rows.length;
            pen.fillStyle="#f2f5f6";
            pen.fillRect(0,0,sheet.width,sheet.height);
            const samples=[];
            turn(false);
            // 검토판의 실제 렌더러를 베이스와 착장에 모두 사용한다.
            document.getElementById("stage").style.cssText="width:440px;height:590px;flex:none";
            await new Promise(r=>requestAnimationFrame(r));
            for(let j=0;j<rows.length;j++){
                const row=rows[j];
                choose(row.action);
                state.frame=row.frame-1;state.mode=row.mode;state.pitch=0;state.pan=[0,0];
                state.autoPortrait=false;state.guide=false;state.portrait=!!row.portrait;state.bones=false;state.clay=false;state.scale=1;
                if(state.frame<0||state.frame>state.frames)throw Error("프레임 범위 오류");
                const poses=[];
                for(const [i,degrees]of orientations.entries()){
                    state.yaw=degrees;
                    draw();
                    const target=JSON.parse(canvas.dataset.pose);
                    if(target[0]!==row.action||target[1]!==row.frame||gl.getError()!==gl.NO_ERROR)
                        throw Error("동작·프레임 불일치");
                    const y=j*(height+39);
                    pen.fillStyle=(j+i)%2?"#ecf0f4":"#f4f6f9";
                    pen.fillRect(i*width,y,width,height);
                    const w=canvas.width,h=canvas.height,ratio=height/(h*.872);
                    pen.save();pen.beginPath();pen.rect(i*width,y,width,height);pen.clip();
                    const scale=Math.min(ratio,width/w);
                    pen.drawImage(canvas,i*width+(width-w*scale)/2,y+(height-h*scale)/2,w*scale,h*scale);
                    pen.restore();
                    pen.fillStyle=i%2?"#203247":"#263a51";pen.fillRect(i*width,y+height,width,39);
                    pen.font="bold 12px sans-serif";pen.fillStyle="#f7fbff";pen.textAlign="center";
                    pen.fillText(row.title,i*width+width/2,y+height+15,width-10);
                    pen.font="12px sans-serif";pen.fillStyle="#cbe4ed";
                    pen.fillText(row.frame+"f  /  "+(degrees>180?degrees-360:degrees)+"°",i*width+width/2,y+height+31);
                    poses.push(target);
                }
                samples.push(poses);
            }
            return {data:sheet.toDataURL("image/webp",.91).split(",")[1],samples};
        },{rows,width,height});
        if(!/^[a-z0-9_]+$/i.test(code))throw Error("검토판 이름 오류");
        fs.writeFileSync(path.join(request.out,code+".webp"),Buffer.from(batch.data,"base64"),{flag:"wx"});
        results.push({code,rows,frames:batch.samples});
    }
    // 고정된 정면에서 실제 눈매와 양손을 확대한다. 전신 회전표와 같은 GLB·렌더러를 쓴다.
    const detail=await page.evaluate(({frames,title})=>{
        const paper=document.createElement("canvas"),c=paper.getContext("2d");
        const cw=428,ch=293,margin=34,gutter=12,step=ch+59;
        paper.width=cw*3+2*margin+2*gutter;paper.height=105+4*step+22;
        c.fillStyle="#f4f7fa";c.fillRect(0,0,paper.width,paper.height);
        c.fillStyle="#1c314a";c.font="bold 31px sans-serif";
        c.fillText(title+"   /   정면 응시와 손바닥 회전",margin,52);
        c.font="16px sans-serif";c.fillStyle="#486179";
        c.fillText("고개를 돌려도 두 눈은 정면을 봅니다. 아래 두 줄은 손목을 돌릴 때 손가락과 팔의 윤곽이 이어지는지 보여 줍니다.",margin,82);
        const base=meta.face.slice(),result=[];
        choose("Yoga");
        state.bones=false;state.clay=false;state.guide=false;state.autoPortrait=false;
        state.pan=[0,0];state.portrait=true;state.yaw=0;
        const captions=["착장  ·  정면 응시","소체  ·  눈썹과 홍채","소체  ·  손과 손목","착장  ·  왼팔"];
        for(let row=0;row<4;row++)for(let col=0;col<3;col++){
            const frame=frames[row][col];
            state.mode=row===1||row===2?"base":"worn";
            state.frame=frame-1;
            state.pitch=row===2?-16:0;
            state.scale=[1.78,2.24,2.55,.82][row];
            pose();
            const wrist=joint("hand_l"),shoulder=joint("upperarm_l");
            if(row<2)meta.face=[base[0],base[1]-meta.height*.014,base[2]];
            else if(row===2)meta.face=[wrist[0]+meta.height*.025,wrist[1],wrist[2]];
            else meta.face=[.5*(wrist[0]+shoulder[0])+meta.height*.035,wrist[1],wrist[2]];
            draw();
            const actual=JSON.parse(canvas.dataset.pose);
            if(actual[0]!=="Yoga"||actual[1]!==frame||gl.getError()!==gl.NO_ERROR)
                throw Error("응시·손 확대의 자세 불일치");
            result.push(actual);
            const x=margin+(cw+gutter)*col,y=105+step*row;
            c.fillStyle=row===2?"#e4eef2":"#e6edf4";c.fillRect(x,y,cw,ch);
            const width=canvas.width,height=width*ch/cw;
            c.drawImage(canvas,0,(canvas.height-height)/2,width,height,x,y,cw,ch);
            c.fillStyle="#1e3449";c.font="bold 17px sans-serif";c.textAlign="left";
            c.fillText(captions[row],x+2,y+ch+27);
            c.fillStyle="#11776b";c.textAlign="right";c.fillText(frame+" f",x+cw-3,y+ch+27);
        }
        meta.face=base;
        return {frames:result,data:paper.toDataURL("image/webp",.95).split(",")[1]};
    },request.detail);
    fs.writeFileSync(path.join(request.out,"focus.webp"),Buffer.from(detail.data,"base64"),{flag:"wx"});
    const movementCheck=await page.evaluate(async()=>{
        const buttons=()=>Array.from(document.querySelectorAll("[data-clip]"));
        const samples={};
        for(const b of buttons()){
            const name=b.dataset.clip;
            b.click();seek(0);draw();
            const start=vertexPose.slice();
            const at=name==="Yoga"?424:name===meta.hello?21:Math.max(1,Math.floor(state.frames*.28));
            seek(at);draw();
            const delta=vertexPose.reduce((d,x,k)=>Math.max(d,Math.abs(x-start[k])),0);
            if(state.name!==name||delta<1e-5||!Number.isFinite(delta))throw Error(name+" 실제 본 변화 누락");
            samples[name]={frames:state.frames+1,frame:at+1,delta};
        }
        const tabs=[];
        if(hand.data){
            const prior=[state.name,state.frame,state.mode];
            const poseBefore=vertexPose.slice();
            for(const [id,prop] of [["handTab",false],["gripTab",true]]){
                if($(id).hidden)continue;
                $(id).click();draw();
                if(!hand.active||!!gesture().prop!==prop)throw Error("손 시험 전환 오류 "+id);
                for(const side of ["l","r"]){
                    document.querySelector('[data-hand="'+side+'"]').click();
                    const first=vertexPose.slice();seek(0);draw();
                    if(!vertexPose.some((v,k)=>Math.abs(v-first[k])>1e-5))throw Error("손 회전 누락 "+side);
                    seek(24);draw();
                }
                tabs.push(id);
            }
            $("bodyTab").click();draw();
            if(hand.active||hand.edited||prior.some((v,i)=>v!==[state.name,state.frame,state.mode][i])||
              vertexPose.some((v,k)=>Math.abs(v-poseBefore[k])>1e-6))throw Error("손 시험 뒤 원래 동작 복귀 실패");
        }
        if(gl.getError()!==gl.NO_ERROR)throw Error("동작판 프레임 전환 중 WebGL 오류");
        return {samples,tabs};
    });
    if(errors.length)throw Error(errors.join(","));
    process.stdout.write(JSON.stringify({results,loaded,detail:detail.frames,movementCheck}));
}finally{
    await browser.close();
}
