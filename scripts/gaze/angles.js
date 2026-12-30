// 같은 시점의 사선·측면을 한 WebGL 캔버스의 보조 구역에 배치한다.
// viewport는 [왼쪽, 아래쪽, 폭, 높이] 실제 픽셀이고 주 관찰 카메라를 반환한다.
function eyePanels(canvas, sign, cameras, paint) {
    const w=canvas.width,h=canvas.height,scale=h/Math.max(1,canvas.getBoundingClientRect().height);
    const narrow=w<h*1.03, pair=sign!==0;
    for(const id of ["oblique","profile"])document.getElementById(id).hidden=!pair;
    let primary=[0,0,w,h];
    if(pair){
        // 영역들은 실제 픽셀 경계에서 나눈다. 같은 GLB를 한 프레임에서 세 방향으로 그린다.
        const end=narrow?Math.floor(h*.38):Math.floor(w*.61),half=Math.floor((narrow?w:h)/2);
        primary=narrow?[0,end,w,h-end]:[0,0,end,h];
        const panels=narrow?[[0,0,half,end],[half,0,w-half,end]]:
            [[end,half,w-end,h-half],[end,0,w-end,half]];
        const eye=sign===1?"L":"R", region=cameras[eye];
        for(const [i,box] of panels.entries()){
            const angle=sign*(i?90:45);
            const side=document.getElementById(i?"profile":"oblique");
            const [x,y,cw,ch]=box;
            side.firstElementChild.textContent=(sign===1?"좌 ":"우 ")+angle+"°";
            Object.assign(side.style,{left:100*x/w+"%",top:100*(h-y-ch)/h+"%",width:100*cw/w+"%",height:100*ch/h+"%"});
            // 각도 표시는 별도 띠에 둔다. 높이 올린 눈썹 끝을 글자로 덮지 않는다.
            const visibleHeight=Math.max(1,ch-Math.ceil(side.firstElementChild.offsetHeight*scale));
            const [dx,dy,dz]=region.size;
            const projected=i?dz:(dx+dz)*Math.SQRT1_2;
            const extent=1.2*Math.max(dy,projected*visibleHeight/cw);
            paint([x,y,cw,visibleHeight],angle,region.center,extent);
        }
    }
    return primary;
}
