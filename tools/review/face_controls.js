// 표정 제어는 본·모프를 교체한다. 해석용 곡선은 같은 정지 자세의 피부 삼각형 단면이다.
const scan=meta.faceStudy;
const faceNames=scan?Object.fromEntries(Object.entries(scan.names).map(([key,v])=>[key,v.label])):
    {neutral:"중립",smile:"미소",open:"입 벌림"};
const curveCache=new Map();
const posing={visible:false,auto:null,area:"cheek",all:Object.keys(faceNames)};
function decodeCurve(key){
    const i=scan.names[key].index;
    if(!curveCache.has(i)){
        const bytes=decode(scan.curves[i]);
        if(bytes.length!==scan.count*scan.rows.length*2)throw Error("얼굴 단면 수가 다릅니다.");
        curveCache.set(i,new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength));
    }
    return curveCache.get(i);
}
function faceSlice(key){
    const buf=decodeCurve(key),n=scan.rows.length;
    const col=Math.round((state.yaw+90)/scan.step);
    return scan.rows.map((_,i)=>buf.getInt16((col*n+i)*2,true)*scan.scale);
}
function selectedHeight(row){
    const region=scan.areas[posing.area];
    let max=-1,idx=0;
    for(const [i,y]of scan.levels.entries()){
        if(y<region.low||y>region.high)continue;
        for(const n of scan.steps){
            if(i<n||i+n>=row.length)continue;
            const d=Math.max(0,(row[i-n]+row[i+n])*.5-row[i]);
            if(d>max){max=d;idx=i}
        }
    }
    return idx;
}
function paintSection(project,pixels){
    if(!scan||!fine.on||!posing.visible||Math.abs(state.pitch)>.00001)return;
    const current=faceSlice(fine.pose),origin=faceSlice("neutral");
    const sign=state.yaw<0?1:-1;
    function point(row,i){
        const [x0,y0]=project([0,scan.rows[i]*.001,0]);
        return [x0+sign*row[i]*pixels*.001,y0]
    }
    function trace(row,ink,width,dash=[],lo=-1,hi=2){
        ctx.strokeStyle=ink;ctx.lineWidth=width;ctx.setLineDash(dash);ctx.beginPath();let start=true;
        for(const [i,y]of scan.levels.entries()){
            if(y<lo||y>hi)continue;
            const [x0,y0]=point(row,i);
            if(start)ctx.moveTo(x0,y0);else ctx.lineTo(x0,y0);
            start=false;
        }
        ctx.stroke();
    }
    ctx.save();ctx.lineJoin="round";ctx.lineCap="round";
    const area=scan.areas[posing.area];
    trace(current,"#173345d4",3.8);
    trace(current,"#a4f2e4",1.6);
    trace(current,"#00af95",2.3,[],area.low,area.high);
    if(fine.pose!=="neutral")trace(origin,"#ef8e43",1.65,[4,4]);
    const i=selectedHeight(current),[x,y]=point(current,i);
    ctx.setLineDash([]);ctx.beginPath();ctx.arc(x,y,4,0,2*Math.PI);
    ctx.fillStyle="#087665";ctx.strokeStyle="white";ctx.lineWidth=1.5;ctx.fill();ctx.stroke();ctx.restore();
}
function stopPoses(){
    clearInterval(posing.auto);posing.auto=null;
    if(!scan)return;
    $("poseCycle").textContent="표정 순회";$("poseCycle").setAttribute("aria-pressed","false");
}
function choosePose(key,manual=true){
    if(!fine.on||!Object.hasOwn(faceNames,key))return;
    if(manual)stopPoses();
    fine.pose=key;sync();repaint();
}
function shiftPose(n,manual=true){
    const {all}=posing;
    choosePose(all[(all.indexOf(fine.pose)+n+all.length)%all.length],manual);
}
function togglePoses(){
    if(posing.auto!==null){stopPoses();return}
    stopSweep();
    $("poseCycle").textContent="순회 멈춤";$("poseCycle").setAttribute("aria-pressed","true");
    shiftPose(1,false);
    posing.auto=setInterval(()=>shiftPose(1,false),2100);
}
function jumpSection(which){
    const choice=scan.names[fine.pose].zones[posing.area][which];
    stopPoses();posing.visible=true;fineAngle(choice.yaw,true);
}
function jumpRim(){
    const index=state.yaw<0?0:1;
    const hit=scan.names[fine.pose].contour[index];
    if(!hit)return;
    stopPoses();posing.area="lip";posing.visible=true;fineAngle(hit.angle,true);
}
function syncForm(){
    if(!scan||!fine.on)return;
    const cue=scan.names[fine.pose],a=scan.areas[posing.area];
    const text=n=>(n>0?"+":"")+Number(n).toFixed(1)+"°";
    $("poseSelect").value=fine.pose;
    $("poseNumber").textContent=(posing.all.indexOf(fine.pose)+1)+" / "+posing.all.length;
    $("faceZone").value=posing.area;
    $("otherSide").disabled=state.yaw===0;
    const flat=Math.abs(state.pitch)<.00001;
    const enable=posing.visible&&flat;
    $("showLine").setAttribute("aria-pressed",String(enable));
    $("showLine").textContent=posing.visible&&!flat?"수평으로 맞추기":enable?"단면 끄기":"단면 보기";
    $("guide").dataset.section=enable?posing.area:"off";
    $("guide").dataset.facePose=fine.pose;
    $("detailLow").textContent=text(cue.zones[posing.area][0].yaw);
    $("detailHigh").textContent=text(cue.zones[posing.area][1].yaw);
    const rim=cue.contour[state.yaw<0?0:1];
    $("checkRim").hidden=!rim;
    if(rim)$("checkRim").textContent="윤곽 단차  "+text(rim.angle);
    $("peakNote").textContent=enable?"초록은 "+a.title+" 피부입니다. "+(fine.pose==="neutral"?"점은 이 각도에서 안쪽으로 가장 굽은 위치입니다.":"주황 점선은 중립입니다.")+" 가려진 피부도 표시합니다.":
        "양 사선에서 "+a.title+" 굴곡이 큰 곳을 엽니다. 모양에 따라 정상적인 곡선일 수 있습니다.";
    $("poseMissing").hidden=!cue.missing.length;
    $("poseMissing").textContent=cue.missing.length?"이 모델에서 제외한 키  "+cue.missing.join(", "):"";
}
function installForm(){
    if(!scan){$("facesPanel").hidden=$("curvesPanel").hidden=true;return}
    const list=$("poseSelect"),groups=new Map();
    for(const key of posing.all){
        const cue=scan.names[key];
        if(!groups.has(cue.group)){
            const g=document.createElement("optgroup");g.label=cue.group;list.append(g);groups.set(cue.group,g);
        }
        groups.get(cue.group).append(new Option(cue.label,key));
    }
    for(const [key,item]of Object.entries(scan.areas))$("faceZone").append(new Option(item.title,key));
    list.onchange=e=>choosePose(e.target.value);
    $("prevPose").onclick=()=>shiftPose(-1);$("nextPose").onclick=()=>shiftPose(1);
    $("poseCycle").onclick=togglePoses;
    $("otherSide").onclick=()=>fineAngle(-state.yaw);
    $("faceZone").onchange=e=>{posing.area=e.target.value;syncForm();repaint()};
    $("detailLow").onclick=()=>jumpSection(0);$("detailHigh").onclick=()=>jumpSection(1);
    $("checkRim").onclick=jumpRim;
    $("showLine").onclick=()=>{
        const flat=Math.abs(state.pitch)<.00001;
        posing.visible=!flat||!posing.visible;
        if(!flat)state.pitch=0;
        sync();repaint();
    };
    $("neutralHold").onclick=()=>choosePose("neutral");
}
