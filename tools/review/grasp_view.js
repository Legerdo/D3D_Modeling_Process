// 피부 검사와 같은 삼각면을 쓴다. 물체는 인계 GLB에 저장하지 않는다.
const basket=()=>hand.active&&hand.key==="Basket";
const propCache=new Map();
let propShader=null, secondPass=false;
function localBasis(){
  const b=palm().basis,s=hand.side==="l"?-1:1;
  return [s*b[0],s*b[3],s*b[6], b[1],b[4],b[7], b[2],b[5],b[8]];
}
function objectOrigin(){
  const b=localBasis(), v=gesture().centers[poseIndex()];
  return palm().center.map((x,i)=>x+.001*(v[0]*b[i]+v[1]*b[i+3]+v[2]*b[i+6]));
}
function oppositeHand(w,y,h){
  // 각 손목을 따로 배치한다. 두 손이 마주 보는 농구공의 중심을 공유한다.
  const side=hand.side;
  secondPass=true;
  hand.side=side==="l"?"r":"l";
  pose();syncSkin();panel("worn",0,y,w,h);
  hand.side=side;secondPass=false;
  pose();syncSkin();
}
function gripText(){
  const dims={Ball:"지름 46 mm",Basket:"지름 240 mm · 양손목 별도 배치",Cup:"지름 72 mm · 높이 144 mm",
    Rod:"지름 30 mm",Card:"두께 1 mm",Pen:"지름 10 mm",Guard:"내경 29 mm · 작동부 없음"};
  $("kind").textContent=hand.data.titles[hand.key]+" · 파지";
  $("objectToggle").textContent=hand.hidden?"물체 표시":"물체 숨김";
  $("objectToggle").setAttribute("aria-pressed",hand.hidden);
  const fingers={index:"검지",thumb:"엄지",middle:"중지",ring:"약지",pinky:"소지",hand:"손바닥"};
  const gaps=Object.entries(gesture().nearest).filter(([,d])=>d<=2)
    .map(([k,d])=>fingers[k]+" "+d.toFixed(2));
  $("contact").textContent=dims[hand.key]+" · 끝 자세의 근접 간격(mm) "+gaps.join(" / ");
  $("note").textContent="25개 표본에서 손 피부와 물체의 교차를 확인했습니다. 무게와 마찰은 계산하지 않습니다.";
  const views=all("[data-view],[data-angle]");
  if(basket()){views[0].textContent="정면";views[4].textContent="뒤";}
}
function makePropShader(){
  const prog=gl.createProgram();
  const vertex=`
    layout(location=0) in vec3 p;
    uniform mat3 basis;
    uniform vec3 offset;
    uniform vec2 zoom;
    out vec3 pos,local;
    void main(){
      local=p;pos=basis*(p*.001)+offset;
      gl_Position=vec4(pos.xy*zoom,-pos.z*zoom.y/16.,1.);
    }`;
  const fragment=`
    in vec3 pos,local;
    uniform int kind;
    out vec4 color;
    void main(){
      vec3 n=normalize(cross(dFdx(pos),dFdy(pos)));
      float l=clamp(dot(n,normalize(vec3(-.38,.63,.85))),0.,1.);
      vec3 rgb=vec3(.08,.49,.50);
      float x=local.x;
      if(kind==0){
        rgb=vec3(.91,.36,.18);
        if(abs(x)<1.25)rgb=vec3(.98,.88,.6);
      }else if(kind==1){
        rgb=vec3(.89,.385,.13);
        vec3 b=local/120.;
        float line=min(min(abs(b.y),abs(b.z)),min(abs(b.x),abs(abs(b.x)-.59-.19*b.z*b.z)));
        rgb=mix(vec3(.12,.085,.065),rgb,smoothstep(.017,.025,line));
      }else if(kind==2){
        if(x>61.||abs(x+48.)<2.||abs(x+55.)<1.)rgb=vec3(.92,.91,.77);
        if(length(local.yz)<33.6&&x<66.)rgb*=.78;
      }else if(kind==3){
        rgb=vec3(.33,.45,.56);if(abs(x)>95.)rgb=vec3(.97,.66,.22);
      }else if(kind==4){
        rgb=vec3(.13,.35,.56);if(local.z>10.&&local.z<19.)rgb=vec3(.11,.16,.23);
        if(local.y>12.&&local.y<28.&&local.z<1.&&local.z> -10.)rgb=vec3(.97,.76,.33);
      }else if(kind==5){
        rgb=vec3(.96,.54,.085);if(x>52.||x< -63.)rgb=vec3(.1,.22,.28);
      }else{rgb=vec3(.14,.44,.54);if(abs(x)>2.8)rgb=vec3(.94,.6,.16);}
      color=vec4(rgb*(.47+.57*l)+.09*pow(l,15.),1.);
    }`;
  for(const [type,code] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]){
    const shader=gl.createShader(type);
    gl.shaderSource(shader,"#version 300 es\nprecision highp float;\n"+code);
    gl.compileShader(shader);
    if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader));
    gl.attachShader(prog,shader);gl.deleteShader(shader);
  }
  gl.linkProgram(prog);
  if(!gl.getProgramParameter(prog,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(prog));
  return prog;
}
function drawProp(camera,center,zx,zy){
  if(hand.hidden||secondPass)return;
  const key=hand.key,item=hand.data.objects[key];
  const old=gl.getParameter(gl.CURRENT_PROGRAM);
  propShader ||= makePropShader();
  gl.useProgram(propShader);
  if(!propCache.has(key)){
    const vao=gl.createVertexArray();gl.bindVertexArray(vao);
    buffer(new Float32Array(item.vertices));
    gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0);
    buffer(new Uint16Array(item.faces),gl.ELEMENT_ARRAY_BUFFER);
    propCache.set(key,vao);
  }
  gl.bindVertexArray(propCache.get(key));
  const u=k=>gl.getUniformLocation(propShader,k);
  gl.uniform2f(u("zoom"),zx,zy);
  gl.uniform1i(u("kind"),["Ball","Basket","Cup","Rod","Card","Pen","Guard"].indexOf(key));
  const orient=compose3(localBasis(),gesture().axes[poseIndex()]);
  gl.uniformMatrix3fv(u("basis"),false,compose3(camera,orient));
  const d=objectOrigin().map((x,i)=>x-center[i]);
  gl.uniform3fv(u("offset"),[0,1,2].map(i=>camera[i]*d[0]+camera[i+3]*d[1]+camera[i+6]*d[2]));
  gl.disable(gl.CULL_FACE);gl.drawElements(gl.TRIANGLES,item.faces.length,gl.UNSIGNED_SHORT,0);
  gl.bindVertexArray(null);gl.useProgram(old);
}
