const {chromium}=require('playwright'),assert=require('assert')
;(async()=>{const b=await chromium.launch({channel:'msedge'});try{let p=await b.newPage(),errors=[]
p.on('pageerror',e=>{console.log(e.message);errors.push(e.message)})
let dirty=0,stay=false
p.on('dialog',async d=>{if(d.message().includes('系统设置尚未保存'))dirty++;if(stay&&d.message().includes('放弃当前编辑')){stay=false;await d.dismiss();return}console.log(d.message());await d.accept()})
p.setDefaultTimeout(1900)
await p.route('http://localhost/**',r=>r.request().url().endsWith('css')?r.fulfill({path:'www/ui.css',contentType:'text/css'}):r.fulfill({body:'<html><body style="margin:0"><notify-family-panel></notify-family-panel></body></html>',contentType:'text/html'}))
await p.goto('http://localhost/')
await p.addScriptTag({path:'www/panel.js'})
await p.evaluate(()=>{window.db={accounts:[],groups:[],people:[],rules:[],templates:[],deleted:[],history:[],settings:{keep:30,retry:0}};window.panel=document.querySelector('notify-family-panel');panel.hass={states:{'sensor.balance':{state:'22',attributes:{unit_of_measurement:'元',friendly_name:'余额'}}},services:{notify:{mobile_phone:{}}},callWS:async ({op,data})=>{if(op==='delete')db.history=db.history.filter(x=>!data.ids.includes(x.id));if(op==='save')window.db=structuredClone(data);if(op==='preview')return {title:'test',body:'22',next:[]};return structuredClone(db)}}})
const click=async t=>p.getByRole('button',{name:t,exact:true}).first().click(),fill=(n,t)=>p.getByLabel(n,{exact:true}).first().fill(t)
const navNames=['通知概览','通知规则','模板库','渠道账号','接收人与群组','发送记录','系统设置']
const heading=async title=>{
 assert.equal(await p.locator('h1').textContent(),title)
 assert.equal(await p.locator('nav .hot').textContent(),'通知规则')
 assert(await p.evaluate(()=>panel.scrollWidth<=innerWidth),'overflow '+title)
}
for(const width of [390,1366]){
 await p.setViewportSize({width,height:800})
 assert.deepEqual(await p.locator('nav button').allTextContents(),navNames)
 for(const name of navNames){
  await click(name);await p.locator('h1').filter({hasText:name}).waitFor()
  assert(await p.evaluate(()=>panel.scrollWidth<=innerWidth),'overflow '+name)
 }
 for(const page of ['通知规则','通知概览']){
  await click(page);await click('＋ 新建通知');await heading('新建通知')
  assert.equal(await p.getByLabel('名称',{exact:true}).first().inputValue(),'')
  await click('取消');await heading('通知规则')
 }
 await click('＋ 新建通知');await fill('名称','未保存');stay=true;await click('模板库');await heading('新建通知')
 assert.equal(await p.getByLabel('名称',{exact:true}).first().inputValue(),'未保存')
 await click('取消');await heading('通知规则')
 await click('从模板创建');assert.equal(await p.locator('nav .hot').textContent(),'模板库')
 await p.getByText('使用模板',{exact:true}).nth(3).click();await heading('从模板创建 · 话费余额')
 await click('取消');await heading('通知规则')
}
console.log('7 navigation pages + both new paths and template path at 390/1366')
await click('渠道账号');await click('＋ 新增');await fill('名称','HA test');await p.locator('select').first().selectOption('ha');await p.locator('select').last().selectOption('notify.mobile_phone');await click('保存')
await click('接收人与群组');await click('＋ 新增');await fill('名称','本人');await p.locator('input[type=checkbox]').first().check();await click('保存')
await click('模板库');await p.locator('button').filter({hasText:'使用模板'}).nth(3).click()
await p.getByText('{话费余额}',{exact:true}).last().click();await p.locator('[data-source]').last().fill('sensor.balance');await p.locator('[data-source]').last().blur();await click('完成绑定')
await p.getByText('{剩余流量}',{exact:true}).last().click();await p.locator('[data-source]').last().fill('sensor.balance');await p.locator('[data-source]').last().blur();await click('完成绑定')
for(let s of ['本人','HA test','启用自动通知'])await p.getByLabel(s,{exact:true}).check()
await click('保存');let rules=await p.evaluate(()=>db.rules);console.log("saved rule",rules[0].name);assert.equal(rules[0].bindings.话费余额.entity,'sensor.balance');assert.equal(rules[0].people.length,1);await click('编辑');await click('模拟测试');await click('验证触发');await click('按条件模拟发送');await click('重置测试');await click('取消');await click('接收人与群组');await click('群组管理');await click('＋ 新增');await fill('名称','全家');await p.getByLabel('本人',{exact:true}).check();await click('保存');assert.equal(await p.evaluate(()=>db.groups.length),1)
await click('系统设置');await click('保存设置');await click('模板库');await click('删除');await click('恢复 · 家庭早报');assert.equal(await p.evaluate(()=>db.deleted.length),0)
await click('发送记录');await click('重置');await click('通知概览');await click('＋ 新建通知');await p.locator('select').first().selectOption('1');await p.locator('[data-source]').first().fill('sensor.balance');await p.locator('[data-source]').first().blur();await p.locator('select').nth(2).selectOption('unit_of_measurement');assert((await p.locator('[data-state]').first().textContent()).includes('元'));await click('＋ 添加条件');await click('移除');await click('原始变量');await click('彩色标签');await fill('显示名称（可包含表情）','👴爷爷');await click('＋ 添加触发实体')
await p.locator('[data-source]').first().fill('binary_sensor.mum');await p.locator('[data-source]').first().blur()
await fill('显示名称（可包含表情）','妈妈');await p.getByLabel('使用独立标题和正文').check();await click('原始变量')
await p.locator('#ownbody').fill('欢迎 {姓名}');await p.getByLabel('模拟来源').selectOption('0');await click('模拟测试')
assert.equal(await p.evaluate(()=>panel.draft.sources[0].label),'👴爷爷')
await p.getByLabel('模拟来源').selectOption('1');assert.equal(await p.locator('#ownbody').inputValue(),'欢迎 {姓名}')
await click('保存');assert.equal(await p.evaluate(()=>db.rules.at(-1).sources.length),2)
await p.getByText('编辑',{exact:true}).last().click();await p.getByLabel('模拟来源').selectOption('1');await click('原始变量');assert.equal(await p.locator('#ownbody').inputValue(),'欢迎 {姓名}')
await click('删除当前来源');await click('取消');await p.getByText('删除',{exact:true}).last().click()
await click('渠道账号');await click('＋ 新增');await fill('名称','微信');await p.locator('input[type=password]').fill('mock1,mock2');await click('保存');assert.equal(await p.evaluate(()=>db.accounts.length),3)
await click('＋ 新增');await p.locator('select').first().selectOption('mail');await p.locator('select').nth(1).selectOption('smtp.qq.com');assert.equal(await p.locator('input[type=number]').first().inputValue(),'465');await click('取消')
await p.evaluate(()=>db.history.push({id:'x',name:'test',status:'失败',channel:'mail',time:'2026-12-18T12:00',route:'邮箱'}));await click('发送记录');await click('查询 / 刷新');await click('全选');await click('取消全选');await click('删除');assert.equal(await p.evaluate(()=>db.history.length),0)
for(let i=0;i<7;i++){await click('模板库');await p.getByText('使用模板',{exact:true}).nth(i).click();await heading('从模板创建 · '+await p.evaluate(i=>panel.templates()[i].name,i));await click('模拟测试');await click('重置测试');await click('取消')}
await click('通知规则')
for(const width of [390,1366]){
 await p.setViewportSize({width,height:800})
 for(const action of ['编辑','复制']){
  await click(action);await heading(action+'通知 · 话费余额');await click('取消');await heading('通知规则')
 }
}
await click('复制');await heading('复制通知 · 话费余额');await click('保存');assert.equal(await p.evaluate(()=>db.rules.length),2);await p.getByText('删除',{exact:true}).last().click();assert.equal(await p.evaluate(()=>db.rules.length),1)
await click('编辑');await heading('编辑通知 · 话费余额');let mode=p.getByLabel('触发方式');await mode.selectOption('time');for(let freq of ['weekly','daily','monthly','once'])await p.getByLabel('重复',{exact:false}).first().selectOption(freq);await mode.selectOption('interval');await heading('编辑通知 · 话费余额');await fill('间隔','4');await click('取消')
await click('模板库');await click('复制');await click('保存');assert.equal(await p.evaluate(()=>db.templates.length),1);await p.getByText('删除',{exact:true}).last().click();assert.equal(await p.evaluate(()=>db.deleted.length),0)
await click('接收人与群组');await click('复制');await click('保存');assert.equal(await p.evaluate(()=>db.people.length),2);await p.getByText('删除',{exact:true}).last().click();await click('群组管理');await click('复制');await click('保存');await p.getByText('删除',{exact:true}).last().click()
await click('渠道账号');await click('复制');await click('保存');await p.getByText('删除',{exact:true}).last().click();await click('通知概览')
await p.clock.setFixedTime(new Date('2026-12-18T17:00:00Z'))
await p.evaluate(()=>{panel.h.config={time_zone:'Asia/Shanghai'};panel.draw()})
await click('0 · 查看');assert.equal(await p.evaluate(()=>panel.filters.from),'2026-12-19')
await click('系统设置');await fill('失败后重试次数（0–5）','4');await click('通知概览')
await p.evaluate(()=>db.settings.retry=3);await click('系统设置');assert.equal(await p.getByLabel('失败后重试次数（0–5）').inputValue(),'3')
await click('通知规则');await click('＋ 新建通知');await p.locator('select').first().selectOption('1')
for(const [op,before,after] of [['eq','off','on'],['gt','80','81'],['online','unavailable','on'],['lt','80','79']]){
 await p.evaluate(op=>{let s=panel.draft.sources[0];s.op=op;s.value=op==='eq'?'on':'80';delete s.field;panel.draw()},op)
 for(let i=0;i<2;i++){await click('模拟测试');assert.deepEqual(await p.evaluate(()=>[panel.test.before,panel.test.after,panel.test.sample]),[before,after,true])}
}
await click('取消');await click('渠道账号');await click('＋ 新增');await fill('名称','trimmed')
await p.locator('input[type=password]').fill('  fakeToken，');await click('保存')
assert.equal(await p.evaluate(()=>db.accounts.at(-1).secret),'fakeToken')
await p.evaluate(()=>{db.accounts=[{id:'m',kind:'mail',name:'邮件',host:'smtp.old',user:'a',port:465,tls:'ssl',configured:true}]})
await click('系统设置')
const restore=async(host)=>{
 const file=p.waitForEvent('filechooser');await click('恢复本版配置')
 const data=await p.evaluate(host=>{let n=structuredClone(db);n.schema='notify-center-2';n.accounts[0].host=host;return n},host)
 await (await file).setFiles({name:'config.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(data))})
}
await p.evaluate(()=>db.accounts[0].port='465')
await restore('smtp.old')
await p.waitForFunction(()=>panel.db.accounts[0].port==='465',null,{timeout:2000})
assert.equal(await p.locator('dialog').count(),0)
await restore('smtp.new');await p.locator('dialog').waitFor();await click('取消');assert.equal(await p.evaluate(()=>db.accounts[0].host),'smtp.old')
await restore('smtp.new');await p.locator('dialog input').fill('mock-secret');await click('使用');await p.waitForFunction(()=>db.accounts[0].secret==='mock-secret')
await p.evaluate(()=>{db.accounts[0].configured=false;db.accounts[0].user='';delete db.accounts[0].secret})
await restore('relay.example.org')
await p.waitForFunction(()=>db.accounts[0].host==='relay.example.org',null,{timeout:2000})
assert.equal(await p.locator('dialog').count(),0)
await click('通知概览')
await p.evaluate(()=>{db.settings.retry=0;db.settings.keep=30})
const baseline=dirty
await click('系统设置');await fill('失败后重试次数（0–5）','1');await fill('失败后重试次数（0–5）','0')
const retention=p.getByLabel('保留天数',{exact:false})
await retention.selectOption('90');await retention.selectOption('30')
await click('通知概览');assert.equal(dirty,baseline)
await click('系统设置');await fill('失败后重试次数（0–5）','');await click('通知概览');assert.equal(dirty,baseline+1)
await p.evaluate(()=>{
 const orig=Object.getOwnPropertyDescriptor(HTMLElement.prototype,'contentEditable')
 Object.defineProperty(HTMLElement.prototype,'contentEditable',{...orig,get(){return 'inherit'}})
 const probe=document.createElement('notify-family-panel')
 Object.defineProperty(HTMLElement.prototype,'contentEditable',orig)
 panel.supportsRich=probe.supportsRich
})
await click('＋ 新建通知')
assert.equal(await p.locator('.rich').count(),0)
await p.locator('textarea#body').fill('测试 {时间}')
await click('模拟测试')
assert.equal(await p.locator('textarea#body').inputValue(),'测试 {时间}')
console.log('OK: port type, settings normalization and WebView fallback')
assert.equal(errors.length,0);console.log('OK')
}finally{await b.close()}})()
