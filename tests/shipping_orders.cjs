// Run offline with a local Playwright installation and Edge. No server required.
const {chromium}=require("playwright"), assert=require("node:assert/strict"), path=require("node:path"), url=require("node:url");
(async()=>{
 const source=url.pathToFileURL(path.resolve(process.argv[2])).href;
 const browser=await chromium.launch({channel:"msedge",headless:true,args:["--disable-background-networking","--no-first-run"]});
 const widths=[1330,1040,880,770,550,390,320];
 let pages=0;
 try {
  for(const width of widths){
   const p=await browser.newPage({viewport:{width,height:1000},offline:true});
   p.setDefaultTimeout(4500);
   const errors=[];
   p.on("request",r=>{if(r.url()!==source)errors.push(r.url())});
   p.on("pageerror",e=>errors.push(e.message));
   await p.goto(source);
   const at=selector=>p.locator(selector),txt=selector=>at(selector).textContent();
   async function fit(label){
    const sizes=await p.evaluate(()=>[innerWidth,document.documentElement.scrollWidth,
    ...Array.from(document.querySelectorAll(".wrap,.toolbar,.grid,.lead,.chart,.opening,.card,.scenario,.nums,button,.delta>div,.actions,.row,.month,.small-row,.stepper,.ledger,.between"))
      .filter(i=>i.scrollWidth>i.clientWidth+2).map(i=>[i.id,i.className,i.scrollWidth-i.clientWidth])]);
    assert.deepEqual(sizes,[width,width],label+" at "+width);
    assert.deepEqual(errors,[]);
    pages++;
   }
   const compare=name=>at('[data-choice="'+name+'"]');
   assert.equal(await txt("#capacity"),"99.997991%");
   assert.equal(await txt("#badge"),"Below full");
   assert.match(await txt("#consequence"),/169,338,688/);
   assert.match(await txt("#trade"),/8,225,856.*6,436,864.*1,466,122,240/);
   assert.equal(await txt("#coverCount"),"1 of 3 at full service");
   await fit("Default");
   await at("#slider").focus();
   await p.keyboard.press("ArrowRight");
   assert.equal(await txt("#capacity"),"100.036252%");
   assert.equal(await txt("#setting"),"+26");
   assert.equal(await txt("#bills"),"$0");
   assert.equal(await at("#fee").getAttribute("title"),"$518,229,888");
   assert.match(await txt("#precision"),/514,396,032/);
   await at("#pin").click();
   assert.equal(await txt("#keptLegend"),"Kept +26");
   await at("#plus").click();
   assert.equal(await txt("#setting"),"+27");
   await at("#undo").click();
   assert.equal(await txt("#setting"),"+26");
   await at("#undo").click();
   assert.equal(await txt("#keptLegend"),"Kept +25");
   await at("#adj2").click();
   assert.equal(await txt("#setting"),"+26");
   await at('[data-view="high"]').click();
   assert.equal(await txt("#badge"),"Below full");
   await compare("covered").click();
   assert.equal(await txt("#setting"),"+28");
   assert.equal(await txt("#coverCount"),"3 of 3 at full service");
   assert.equal(await txt("#badge"),"Full service");
   await fit("Wide");
   await at("#reserve").fill("7457579008");
   assert.equal(await compare("funded").isEnabled(),true);
   await at("#reserve").fill("7,457,579,009");
   assert.equal(await compare("funded").isDisabled(),true);
   assert.equal(await compare("covered").isEnabled(),true);
   assert.match(await txt("#funding"),/misses your reserve by \$1\./);
   assert.match(await txt("#funding"),/Opening cash starts below/);
   for(const bad of ["","1.7","42,00","1e9","-1","1000000000001"]){
    await at("#reserve").fill(bad);
    assert.equal(await at("#reserve").getAttribute("aria-invalid"),"true");
    assert.match(await txt("#feedback"),/7,457,579,009/);
   }
   await at("#reserve").fill("0");
   for(const [key,n] of [["near",3],["mixed",3],["none",1],["wide",3]]){
    await at("#stress").selectOption(key);
    assert.equal(await at(".scenario").count(),n);
    if(key!=="wide")assert.equal(await compare("covered").locator("span").last().textContent(),"+26");
    await fit("Cases "+key);
   }
   await at("#slider").focus(); await p.keyboard.press("Home");
   assert.equal(await txt("#setting"),"−100");
   assert.equal(await txt("#fee"),"$0");
   assert.equal(await at("#minus").isDisabled(),true);
   await p.keyboard.press("End");
   assert.equal(await txt("#setting"),"+100");
   assert.equal(await at("#plus").isDisabled(),true);
   await at("#minus").click();
   assert.equal(await txt("#setting"),"+99");
   await at("#reset").click();
   assert.equal(await txt("#setting"),"+25");
   for(const [key,minimum] of [["1890-normal","+25"],["1920-hard","+28"],["full","0"],["one_below","+1"],
                              ["underfunded","0"],["infeasible","None"],["surplus","−23"]]){
    await at("#scenario").selectOption(key);
    assert.equal(await compare("covered").locator("span").last().textContent(),minimum);
    if(key==="full"){assert.equal(await txt("#capacity"),"100.000000%");assert.equal(await txt("#badge"),"Full service")}
    if(key==="one_below"){assert.equal(await txt("#capacity"),"99.999994%");assert.equal(await txt("#badge"),"Below full")}
    if(key==="infeasible"||key==="underfunded")assert.equal(await compare("funded").isDisabled(),true);
    if(key==="underfunded")assert.equal(await compare("covered").isEnabled(),true);
    if(key==="infeasible")assert.match(await txt("#consequence"),/Even \+100/);
    assert.equal(await at("#undo").isDisabled(),true);
    await fit(key);
   }
   assert.deepEqual(errors,[]);
   await p.close();
  }
 }finally{await browser.close()}
 console.log(pages+" checked layouts, "+widths.length+" widths, no external requests");
})().catch(e=>{console.error(e);process.exitCode=1});
