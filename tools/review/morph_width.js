// 최초 외관 검사의 한 프레임에서 실제 프로그램이 기대하는 모프 배열 길이만 관측한다.
// 전달 인수·그리기 순서·셰이더 소스·가중치를 바꾸지 않는다.
const watch = globalThis.d3d;
if (!watch.widths) {
    watch.widths=[];
    const saved = new WeakMap();
    const addresses = new WeakSet();
    let current = -1;
    for (const [index,node] of state.gltf.nodes.entries()) {
        if (node.mesh===undefined) continue;
        const weights=node.getWeights.bind(node);
        node.getWeights=(...params)=>{
            current=index;
            return weights(...params);
        };
    }
    const locate=gl.getUniformLocation.bind(gl);
    gl.getUniformLocation=(program,name)=>{
        const handle=locate(program,name);
        if(handle && (name==='u_morphWeights'||name==='u_morphWeights[0]'))addresses.add(handle);
        return handle;
    };
    const upload=gl.uniform1fv.bind(gl);
    gl.uniform1fv=(handle,data,...params)=>{
        if(addresses.has(handle)){
            const program=gl.getParameter(gl.CURRENT_PROGRAM);
            if(!saved.has(program)){
                const all=Array.from({length:gl.getProgramParameter(program,gl.ACTIVE_UNIFORMS)},
                    (_,i)=>gl.getActiveUniform(program,i));
                const active=all.find(u=>u.name==='u_morphWeights[0]'||u.name==='u_morphWeights');
                if (!active)throw new Error("WebGL morph uniform");
                saved.set(program,active.size);
            }
            const width=saved.get(program);
            const begin=params[0]||0;
            const count=params[1]||data.length-begin;
            watch.widths.push([current,count,width]);
        }
        return upload(handle,data,...params);
    };
}
