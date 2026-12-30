// 같은 포즈를 두 카메라에서 그린다. 중간 PNG를 디스크에 남기지 않는다.
import path from "node:path";
import {installFaceTurn} from "./face_turn.mjs";
import fs from "node:fs";
import {pathToFileURL} from "node:url";
import {createRequire} from "node:module";
import {spawn} from "node:child_process";
import {once} from "node:events";

const input=JSON.parse(fs.readFileSync(0,"utf8"));
const require=createRequire(path.join(input.engine,"package.json"));
const {chromium}=require("playwright-core");
const browser=await chromium.launch({executablePath:input.browser,headless:true,
    args:["--disable-background-networking","--disable-sync","--disable-extensions","--enable-webgl","--enable-unsafe-swiftshader"]});
let encoder,ended,log="";
try{
    const context=await browser.newContext({offline:true,viewport:{width:1920,height:1080},serviceWorkers:"block",acceptDownloads:false});
    const page=await context.newPage(),errors=[];
    page.setDefaultTimeout(80000);
    page.on("pageerror",err=>errors.push(err.message));
    await page.goto(pathToFileURL(input.file).href,{waitUntil:"load"});
    await page.waitForSelector("html[data-ready=yes]");
    const hash=await page.evaluate(input.turn?installFaceTurn:async data=>{
        if(meta.asset!==data.hash)throw Error("검토 화면과 영상의 GLB 불일치");
        await document.fonts.ready;
        turn(false);
        const w=1920,h=1080,film=document.createElement("canvas");
        film.width=w;film.height=h;
        const c=film.getContext("2d",{alpha:false}),tint=data.tint;
        const paint=(color,amount)=>{
            const rgb=[1,3,5].map(i=>parseInt(color.slice(i,i+2),16));
            return "rgba("+rgb.join(",")+","+amount+")";
        };
        const box=(x,y,b,d,r,fill)=>{
            c.beginPath();c.roundRect(x,y,b,d,r);c.fillStyle=fill;c.fill();
        };
        const ink="#142538",muted="#506579";
        const copy=(text,x,y,font,color=ink,align="left",max=1650)=>{
            c.textAlign=align;c.font=font;c.fillStyle=color;c.fillText(text,x,y,max);
        };
        const line=(x,y,r,s,color,width=1)=>{
            c.beginPath();c.moveTo(x,y);c.lineTo(r,s);c.lineWidth=width;c.strokeStyle=color;c.stroke();
        };
        const oval=(x,y,r,d,color,width=1)=>{
            c.beginPath();c.ellipse(x,y,r,d,0,0,Math.PI*2);c.lineWidth=width;c.strokeStyle=color;c.stroke();
        };
        const base=meta.height;
        const head=meta.bones.head;
        const eyes=Object.values(data.face.eyes);
        const labels=data.chapters.map(q=>q.label);
        const titleFont="bold 68px 'Malgun Gothic', sans-serif";
        const subs="bold 23px 'Malgun Gothic', sans-serif";
        const mono="bold 20px Consolas, monospace";
        const soft="20px 'Malgun Gothic', sans-serif";
        const roster=data.chapters;
        const render=(cx,cy,ww,hh,focal,px,yaw,pitch)=>{
            state.yaw=yaw;state.pitch=pitch;state.portrait=true;state.pan=[0,-7];
            state.scale=px*base*.367/Math.min(ww,hh);
            meta.face=focal;
            panel("worn",cx,cy,ww,hh);
        };
        let previous=-1;
        window.frameAt=index=>{
            const row=data.rows[index],chapter=roster[row.chapter];
            if(previous!==row.chapter){
                previous=row.chapter;
                state.name=row.clip;state.axis=-1;state.mode="worn";state.playing=false;state.guide=false;
                state.clay=state.bones=false;
                prepareClip(row.clip);
            }
            if(row.frame>state.frames||row.frame<0)throw Error("구간 오류");
            state.frame=row.frame;
            // 일반 사용자 화면의 크기 조절과 무관하게 영상 좌표를 재설정한다.
            canvas.style.cssText="width:1920px!important;height:1080px!important";
            if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
            gl.disable(gl.SCISSOR_TEST);
            gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
            pose(row.face,row.rest);
            const hip=joint("pelvis");
            if(row.expected&&hip.some((v,i)=>Math.abs(v*1000-row.expected[i])>.15))throw Error("골반 위치 "+index);
            const midpoint=eyes.map(i=>matrices[i].slice(12,15)).reduce((x,y)=>x.map((v,i)=>(v+y[i])*.5));
            const headCenter=matrices[head].slice(12,15);
            const camera=[midpoint[0]*.65+.35*headCenter[0],midpoint[1]+base*.015,midpoint[2]];
            const useJump=chapter.name==="Jump";
            const space=useJump?732:row.live?725:row.clip==="Yoga"?795:863;
            const pixels=space/base;
            const floor=921,angle=row.yaw,pitch=-3.3;
            const z=chapter.name==="SitStand"?-.102:0;
            const focus=[0,(floor-485)/pixels,z];
            const main=[30,10,1040,950];
            render(...main,focus,pixels,angle,pitch);
            const clip=[1120,199,728,590];
            const zoom=700/(base*.244);
            render(...clip,camera,zoom,Math.sin(index*.035)*9,-1.5);
            // 전신의 바깥 네 줄을 직접 읽는다. 높이와 장식 폭이 다른 리그의 잘림을 막는다.
            const [x1,y1,w1,h1]=main, rgba=new Uint8Array(4*(w1*2+h1*2));
            gl.readPixels(x1,h-y1-h1,w1,1,gl.RGBA,gl.UNSIGNED_BYTE,rgba,0);
            gl.readPixels(x1,h-y1-1,w1,1,gl.RGBA,gl.UNSIGNED_BYTE,rgba,4*w1);
            gl.readPixels(x1,h-y1-h1,1,h1,gl.RGBA,gl.UNSIGNED_BYTE,rgba,8*w1);
            gl.readPixels(x1+w1-1,h-y1-h1,1,h1,gl.RGBA,gl.UNSIGNED_BYTE,rgba,8*w1+4*h1);
            for(let i=3;i<rgba.length;i+=4)if(rgba[i]>48)throw Error("전신 구도 바깥 윤곽 "+row.clip+" 영상 프레임 "+(index+1));
            if(gl.getError()!==gl.NO_ERROR)throw Error("GL 오류 "+index);
            const bg=c.createLinearGradient(0,0,1750,1040);
            bg.addColorStop(0,"#fbfcfd");bg.addColorStop(.64,"#e8eef3");bg.addColorStop(1,"#e0e8ed");
            c.fillStyle=bg;c.fillRect(0,0,w,h);
            const halo=c.createRadialGradient(465,466,120,550,534,790);
            halo.addColorStop(0,paint(tint,.16));halo.addColorStop(1,paint(tint,0));
            c.fillStyle=halo;c.fillRect(0,0,w,h);
            // 촬영면의 원근 기준과 양발 아래의 그림자.
            for(let j=0;j<3;j++)oval(550,floor-2,312+j*46,32+j*6,"#455e7829",1.4);
            const m=rotation(-angle,pitch);
            for(const side of ["l","r"]){
                const foot=joint("ball_"+side),heel=joint("foot_"+side);
                const x=(foot[0]+heel[0])*.5,z0=(foot[2]+heel[2])*.5-z;
                const dx=550+pixels*(m[0]*x+m[6]*z0);
                const dy=485-pixels*(m[1]*x-m[4]*focus[1]+m[7]*z0);
                c.save();c.translate(dx,dy);c.scale(1,.116);
                const blur=c.createRadialGradient(0,0,1,0,0,119);
                blur.addColorStop(0,"#21324770");blur.addColorStop(.45,"#21324733");blur.addColorStop(1,"#21324700");
                c.fillStyle=blur;c.globalAlpha=clamp(1.23-foot[1]*3,.21,1);c.fillRect(-124,-124,248,248);c.restore();
            }
            c.drawImage(canvas,...main,...main);
            box(60,50,184,44,22,ink);
            copy("D3D    ·    24 FPS",152,79,"bold 18px 'Segoe UI', sans-serif","#ffffff","center");
            copy("MOTION  STUDY",152,126,"bold 20px Consolas,monospace",muted,"center");
            copy(data.title,1118,111,titleFont,ink,"left",490);
            copy(data.en,1122,153,"bold 24px Consolas,monospace",muted,"left",584);
            copy(String(row.chapter+1).padStart(2,"0")+"  /  "+String(roster.length).padStart(2,"0"),1848,149,"bold 24px Consolas,monospace",muted,"right");
            const [left,top,width,height]=clip;
            c.save();c.beginPath();c.roundRect(...clip,34);c.clip();
            const back=c.createLinearGradient(left,top,left+width,top+height);
            back.addColorStop(0,"#f7fbff");back.addColorStop(1,"#d9e6ec");c.fillStyle=back;c.fillRect(...clip);
            c.fillStyle=paint(tint,.20);c.fillRect(...clip);
            for(let j=0;j<3;j++)oval(left+width/2,top+height/2,263+j*62,263+j*62,"#ffffff99",2);
            c.drawImage(canvas,...clip,...clip);c.restore();
            c.beginPath();c.roundRect(...clip,34);c.lineWidth=2;c.strokeStyle="#ffffffcd";c.stroke();
            const y=840;
            box(1120,y-13,13,61,6,tint);
            copy(chapter.label,1160,y+36,"bold 48px 'Malgun Gothic',sans-serif",ink);
            const elapsed=index-chapter.start;
            if(row.rest)copy(Math.round(angle)+"°",1848,y+31,"bold 36px Consolas,monospace",muted,"right");
            else if(chapter.name==="Shuffle")copy(row.frame<48?"RUNNING MAN":"T-STEP",1848,y+26,"bold 25px Consolas,monospace",muted,"right");
            else copy(({Hello:"HELLO",Walk:"WALK",SitStand:"SIT  /  STAND",Run:"RUN",Jump:"JUMP",Sides:"SIDE STRETCH",Fold:"FOLD",Warrior:"LUNGE",Balance:"BALANCE"})[chapter.name],1848,y+26,"bold 25px Consolas,monospace",muted,"right",245);
            line(1120,925,1848,925,"#8295a850",2);
            line(1120,925,1120+728*(elapsed+1)/chapter.count,925,ink,5);
            box(50,979,1820,72,36,ink);
            for(let i=0;i<roster.length;i++){
                const bright=i===row.chapter;
                const width=1784/roster.length,start=68+i*width;
                if(bright){box(start,989,width-4,52,27,"#f7fcff");box(start+14,1010,10,10,5,tint);}
                copy(labels[i],start+width*.5+(bright?5:0),1023,bright?subs:soft,bright?ink:"#d5e0eb","center",width-49);
            }
            return film.toDataURL("image/png").split(",")[1];
        };
        return meta.asset;
    },{hash:input.hash,turn:input.turn,rows:input.rows,chapters:input.chapters,face:input.face,title:input.title,en:input.en,tint:input.tint});
    if(!input.frames){
        encoder=spawn(input.ffmpeg,["-nostdin","-hide_banner","-v","error","-f","image2pipe","-framerate","24",
            "-vcodec","png","-i","pipe:0","-an","-vf","scale=out_color_matrix=bt709:out_range=limited",
            "-c:v","libx264","-preset","medium","-crf","16","-pix_fmt","yuv420p","-threads","5",
            "-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709","-movflags","+faststart",
            "-n",path.join(input.directory,"Motion.mp4")],{windowsHide:true,stdio:["pipe","ignore","pipe"]});
        ended=once(encoder,"close");
        encoder.stderr.on("data",data=>{log=(log+data.toString()).slice(-1650)});
        encoder.stdin.on("error",err=>errors.push(err.message));
    }
    let count=0;
    for(const frame of input.frames||input.rows.keys()){
        const bytes=Buffer.from(await page.evaluate(i=>window.frameAt(i),frame),"base64");
        if(bytes.length<10000)throw Error("빈 화면 "+frame);
        if(input.frames)fs.writeFileSync(path.join(input.directory,"f"+frame+".png"),bytes);
        else if(!encoder.stdin.write(bytes))await once(encoder.stdin,"drain");
        if(errors.length)throw Error(errors.join(",")+log);
        count++;
    }
    if(encoder){
        encoder.stdin.end();
        const [code]=await ended;
        if(code!==0)throw Error("ffmpeg "+log);
    }
    process.stdout.write(JSON.stringify({hash,count}));
}finally{
    if(encoder&&encoder.exitCode===null)encoder.kill();
    await browser.close();
}
