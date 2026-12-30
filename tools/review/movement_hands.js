// 전신과 손은 같은 GLB와 WebGL 버퍼를 공유한다. 손 시험을 마칠 때 프레임과 투영을 되돌린다.
const indices=new Map();
hand.before=()=>{
    if(fine.on)faceMode(false);
    turn(false);
    if(state.playing)play();
    hand.saved={...state,pan:state.pan.slice()};
    Object.assign(state,{axis:-1,pan:[0,0],guide:false,segment:null,perspective:false,autoPortrait:false});
    document.body.classList.add("hands");
    document.querySelector("aside").scrollTop=0;
};
function exitHands(){
    if(!hand.active)return;
    turn(false);
    if(state.playing)play();
    leaveHand();
    document.body.classList.remove("hands");
    Object.assign(state,hand.saved);
    hand.saved=null;
    $("slider").max=state.frames+1;
    sync();draw();
}
function pickClip(name){
    exitHands();
    if(name&&name!==state.name)choose(name);
}
function syncPlayer(){
    $("slider").max=state.frames+1;
    sync();draw();
}
function handLabels(){
    const i=Math.round(state.frame);
    $("slider").value=i+1;
    $("slider").style.setProperty("--pos",(100*i/state.frames)+"%");
    $("frame").textContent=(i+1)+" / "+(state.frames+1);
    $("time").textContent=showTime(i)+" / "+showTime(state.frames);
    $("clipTitle").textContent=handTitle();
    $("groundStatus").textContent="화면 시범";
    canvas.dataset.pose=JSON.stringify(["hand",hand.side,hand.key,poseIndex()]);
}
