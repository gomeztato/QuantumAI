// Checks of the interactive page, added to it by test_browser.py. They use the page as a person
// would and leave the result in an element, one line per check.
const R=[]; const ok=(n,c,x="")=>R.push((c?"OK   ":"FAIL ")+n+(x!==""?" ["+x+"]":""));
addEventListener("error",e=>R.push("FAIL script error "+e.message));
const key=k=>view.dispatchEvent(new KeyboardEvent("keydown",{key:k,bubbles:true,cancelable:true}));
const ev=(el,t,x,y,o={})=>el.dispatchEvent(new PointerEvent(t,{clientX:x,clientY:y,bubbles:true,pointerType:"mouse",button:0,...o}));
const offs=()=>events.filter((_,i)=>shapes[i].every(s=>s.classList.contains("off"))).length;
try{
 const r0=names.getBoundingClientRect(), r1=circuit.getBoundingClientRect();
 ok("names and circuit have the same height",Math.abs(r0.height-r1.height)<.5&&Math.abs(r0.top-r1.top)<.5);
 ok("every operation can be chosen",events.every((_,i)=>hits[i]&&shapes[i].length));
 ok("nothing is off at the start",offs()===0);
 $("next").click(); ok("step 0",$("step").textContent.startsWith("Column 0 of"),$("step").textContent);
 ok("later operations are off",offs()===events.filter(e=>e.column>0).length,offs());
 for(let i=0;i<columns+5;i++) key("ArrowRight");
 ok("last step",step===columns-1&&$("next").disabled&&offs()===0);
 ok("the step is visible",(()=>{const a=$("now").getBoundingClientRect(),b=view.getBoundingClientRect();return a.left>=b.left&&a.right<=b.right+1})());
 key("ArrowLeft"); ok("one step back",step===columns-2); key("Escape"); ok("Escape shows all",step===-1&&offs()===0);
 $("rank").value="1"; $("rank").dispatchEvent(new Event("change"));
 ok("only rank 1",offs()===events.filter(e=>!e.ranks.includes(1)).length,offs()); $("all").click(); ok("show all resets the rank",$("rank").value===""&&offs()===0);
 const i=events.findIndex(e=>e.communication), h=hits[i][0]; view.scrollLeft=0; let b=h.getBoundingClientRect(); const x=b.left+b.width/2,y=b.top+5;
 ev(h,"pointermove",x,y); ok("hover shows details",!tip.hidden&&tip.textContent.includes(events[i].title),tip.textContent.slice(0,90));
 const t=tip.getBoundingClientRect(); ok("the tip is inside the window",t.left>=0&&t.right<=innerWidth&&t.bottom<=innerHeight);
 ok("the area is over the symbol",document.elementFromPoint(x,y)===h);
 ev(h,"pointerdown",x,y); ev(h,"pointerup",x,y); h.dispatchEvent(new MouseEvent("click",{bubbles:true}));
 ok("click chooses",chosen===i&&$("details").textContent.includes(events[i].title)&&document.querySelector("tr.chosen")?.dataset.i==i);
 const before=chosen; ev(h,"pointerdown",x,y); ev(h,"pointermove",x-120,y); ok("drag moves",view.scrollWidth<=view.clientWidth||view.scrollLeft>100,view.scrollLeft);
 ev(h,"pointerup",x-120,y); hits[0][0].dispatchEvent(new MouseEvent("click",{bubbles:true})); ok("a drag is not a click",chosen===before);
 const n=$("rows").children.length; $("only").click(); ok("list of all",$("rows").children.length===events.length&&n===events.filter(e=>e.communication).length,n+" of "+events.length);
 const last=$("rows").lastElementChild; last.querySelector("button").click(); const a=hits[events.length-1][0].getBoundingClientRect(),c=view.getBoundingClientRect();
 ok("the list goes to the operation",chosen===events.length-1&&a.left>=c.left&&a.right<=c.right+1);
 const w=circuit.getBoundingClientRect().width; $("in").click(); ok("zoom in",circuit.getBoundingClientRect().width>w*1.2,$("zoomed").textContent);
 for(let k=0;k<30;k++)key("-"); ok("smallest zoom",zoom===.2&&$("out").disabled); for(let k=0;k<30;k++)key("+"); ok("largest zoom",zoom===3&&$("in").disabled);
 view.scrollLeft=500; const p=view.clientWidth*.6, at=()=>(view.scrollLeft+p-names.clientWidth)/zoom; 
 setZoom(1); view.scrollLeft=Math.min(400,view.scrollWidth-view.clientWidth); const q=at(), sc=view.scrollLeft;
 view.dispatchEvent(new WheelEvent("wheel",{deltaY:-120,ctrlKey:true,clientX:view.getBoundingClientRect().left+p,bubbles:true,cancelable:true}));
 ok("wheel zooms at the pointer",zoom>1.2&&(sc===0||Math.abs(at()-q)<60),zoom.toFixed(2)+" "+(at()-q).toFixed(1));
 $("fit").click(); ok("fit",view.scrollWidth<=view.clientWidth+2||zoom===.2,zoom.toFixed(2));
 ok("the page does not overflow",document.documentElement.scrollWidth<=innerWidth,document.documentElement.scrollWidth+"/"+innerWidth);
}catch(e){R.push("FAIL exception "+e.stack)}
const pre=document.createElement("pre");pre.id="result";pre.textContent=R.join("\n");document.body.append(pre);
