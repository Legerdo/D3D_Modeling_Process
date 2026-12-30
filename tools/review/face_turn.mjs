// 얼굴 형태 비교 전용. 좌우에 동일한 원점, 배율과 옆각도를 쓴다.
export async function installFaceTurn(data){
    if(meta.asset!==data.hash||!meta.faceStates?.neutral)throw Error("중립 얼굴 또는 GLB 지문 오류");
    await document.fonts.ready;
    turn(false);
    const film=document.createElement("canvas");
    const w=1920,h=1080,area=942,top=99;
    film.width=w;film.height=h;
    const pen=film.getContext("2d",{alpha:false}),ink="#182d40",teal="#0b776b";
    Object.assign(state,{playing:false,axis:-1,mode:"worn",guide:false,bones:false,portrait:true,
                         pitch:0,pan:[0,-7],clay:false,scale:meta.height*.367/data.turn.span});
    meta.face=data.turn.center;
    const text=(s,x,y,font,color,align="left",width=860)=>{
        pen.fillStyle=color;pen.font=font;pen.textAlign=align;pen.fillText(s,x,y,width);
    };
    const rect=(x,y,b,d,r,fill)=>{
        pen.beginPath();pen.roundRect(x,y,b,d,r);pen.fillStyle=fill;pen.fill();
    };
    canvas.style.cssText="width:1920px!important;height:1080px!important";
    const grad=pen.createLinearGradient(0,top,0,top+area);
    grad.addColorStop(0,"#e2ebef");grad.addColorStop(.64,"#f5f8fa");grad.addColorStop(1,"#e8eff2");
    window.frameAt=index=>{
        const angle=data.rows[index].yaw;
        if(!Number.isFinite(angle)||Math.abs(angle)>180)throw Error("각도 오류");
        if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
        gl.disable(gl.SCISSOR_TEST);
        gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
        state.yaw=angle;
        pose(meta.faceStates.neutral,true);
        panel("worn",12,top,area,area);
        panel("base",966,top,area,area);
        pen.fillStyle="#fafcfd";pen.fillRect(0,0,w,h);
        const font="bold 25px 'Malgun Gothic',sans-serif";
        for(let j=0;j<2;j++){
            const x=j?966:12;
            pen.save();
            rect(x,top,area,area,24,grad);pen.clip();
            pen.drawImage(canvas,x,top,area,area,x,top,area,area);pen.restore();
            rect(x+20,top+20,j?171:112,51,25,"rgba(255,255,255,.91)");
            text(j?"얼굴 소체":"착장",x+(j?105:76),top+55,font,ink,"center");
        }
        text(data.title,36,65,"bold 43px 'Malgun Gothic',sans-serif",ink,"left",525);
        text("얼굴 회전    /    중립",w/2,60,"bold 27px 'Malgun Gothic',sans-serif","#51647b","center");
        const special=Math.abs(angle)>=27&&Math.abs(angle)<=63;
        if(special)text("0.5° 간격",1664,61,font,teal,"right");
        text((angle>0?"+":"")+angle.toFixed(1)+"°",1880,68,"bold 47px Consolas,monospace",special?teal:ink,"right");
        rect(32,1058,1856,6,3,"#d3dfe6");
        rect(32,1058,Math.max(1,(angle<0?angle+360:angle)*1856/360),6,3,teal);
        return film.toDataURL("image/png").split(",")[1];
    };
    return meta.asset;
}
