const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const id=()=>crypto.randomUUID?.()||'n'+Date.now()+Math.random().toString(36).slice(2)
const pages={home:'通知概览',rules:'通知规则',templates:'模板库',accounts:'渠道账号',people:'接收人与群组',history:'发送记录',settings:'系统设置'}
const modes={state:'实体状态或属性',time:'定时',interval:'周期',event:'HA 事件',manual:'手动调用'}
const kinds={push:'PushPlus 微信',mail:'SMTP 邮件',ha:'HA 通知'}
const examples=[
['☀️ 家庭早报','早上好！今天是 {日期}\n🌡️ 客厅温度：{室温}\n🌤️ 天气：{天气}\n🔐 大门：{门锁状态}\n🚗 汽车电量：{电量}\n💰 话费余额：{话费余额}'],
['🔓 欢迎 {姓名} 回家！','🔓 门锁 {姓名}开门反馈\n👤 开门人员：{姓名}\n🕒 开门时间：{开门时间}\n📡 欢迎亲爱的 {姓名} 回家！'],
['⚠️ {名称}异常报警','🔔 报警类型：{报警类型}\n🕒 报警时间：{变化后}\n🔋 门锁电量：{电池电量}'],
['📱 联通话费及套餐提醒','💰 话费余额：{话费余额}\n📶 剩余流量：{剩余流量}\n☎️ 剩余通话：{剩余通话}\n📊 套餐流量：{套餐流量}\n📉 已用流量：{已用流量}\n🕒 查询时间：{查询时间}'],
['🚗 {名称}充电完成','🔋 当前电量：{电量}\n🛣️ 剩余续航：{续航}\n📍 车辆位置：{位置}\n🌡️ 车内温度：{车内温度}'],
['⚠️ {名称}离线','📷 离线设备：{名称}\n🕒 离线时间：{触发时间}\n设备状态：{变化后}'],
['🔔 {名称}状态提醒','{实体名称} 从 {变化前} 变为 {变化后}\n时间：{触发时间}']]
const defaults=['家庭早报','大门开锁','门锁报警','话费余额','车辆充满电','摄像头离线','自定义通知'].map((name,i)=>({
scene:i,id:"default"+i,name,title:examples[i][0],body:examples[i][1],
mode:['time','state','state','time','state','state','manual'][i],freq:i===3?'monthly':'daily',time:'08:00',day:1,days:[0],date:'',interval:6,unit:'hour',start:'',entity:'',field:i===2?'alarm_time':'',op:i===1?'eq':i===4?'ge':i===5?'offline':'changed',value:i===4?'100':'on',hold:i===5?180:0,cool:0,delay:i===1?1:0,urgent:false,conditions:[],logic:'all',people:[],accounts:[],on:false,bindings:{},event:''}))
const systems=['时间','触发时间','触发字段','变化前','变化后'].concat(['姓名','名称','实体名称','日期','开门时间','查询时间'])
const opNames={eq:'变为指定值',ne:'变为非指定值',gt:'大于',ge:'大于等于',lt:'小于',le:'小于等于',range:'进入区间'}
const row=(a,b,c='')=>'<div class=row><div class=grow><b>'+esc(a)+'</b><br><small>'+esc(b)+'</small></div>'+c+'</div>'
const box=(t,b)=>'<section><h2>'+esc(t)+'</h2>'+b+'</section>'
const grid=s=>'<div class=grid>'+s+'</div>'
const clone=x=>JSON.parse(JSON.stringify(x))
const settingsEqual=(a,b)=>Object.keys({...a,...b}).every(k=>
 ['retry','keep'].includes(k)&&/^\d+$/.test(a[k])&&/^\d+$/.test(b[k])?Number(a[k])===Number(b[k]):a[k]===b[k])
const owns=(obj,key)=>Object.prototype.hasOwnProperty.call(obj,key)
const supportsPlainText=()=>{
 const el=document.createElement('div')
 el.setAttribute('contenteditable','plaintext-only')
 return el.contentEditable==='plaintext-only'
}
class FamilyPanel extends HTMLElement{
 constructor(){super();this.supportsRich=supportsPlainText();this.root=this.attachShadow({mode:'open'});this.page='home';this.actions=[];this.selected=new Set;this.filters={};this.target='body'}
 set hass(h){const old=this.h;this.h=h;if(!this.started){this.started=true;this.load()}else if(this.draft){this.refresh();if(Object.values(this.draft.bindings||{}).some(b=>old?.states[b.entity]!==h.states[b.entity]))this.livePreview()}}
 async rpc(op,data={}){return this.h.callWS({type:'ch_notify/center',op,data})}
 async load(){try{this.db=await this.rpc('load');this.settings=null;this.draw()}catch(e){this.root.textContent='通知中心加载失败 · '+e.message;this.started=false}}
 q(sel){return this.root.querySelector(sel)}
 refresh(){this.root.querySelectorAll('[data-state]').forEach(n=>{let s=this.h.states[n.dataset.state],v=n.dataset.attr?s?.attributes[n.dataset.attr]:s?.state;n.textContent='当前值 · '+(v==null?'未读取':typeof v==='object'?JSON.stringify(v).slice(0,300):v)})}
 async commit(c){this.db=await this.rpc('save',c);this.settings=null;this.draft=null;this.selected.clear();this.draw()}
 async go(p){const nav=this.nav=(this.nav||0)+1;if(this.page==='settings'&&this.settings&&!settingsEqual(this.settings,this.db.settings)&&!confirm('系统设置尚未保存，放弃修改？'))return;if(this.draft&&!confirm('离开并放弃当前编辑？'))return;this.settings=null;if(p==='settings'){try{let latest=await this.rpc('load');if(nav!==this.nav)return;this.db=latest}catch(e){alert(e.message);return}}this.page=p;this.ruleQuery='';this.draft=null;this.selected.clear();this.draw()}
 edit(x,copy=false,heading=null){
 this.ruleHeading=heading??((copy?'复制通知':'编辑通知')+' · '+x.name)
 this.pick=0;this.cooldowns={};this.variable=null;this.draft=clone(x);if(copy){this.draft.id=id();this.draft.name+=' · 副本';this.draft.on=false;delete this.draft.configured;delete this.draft.secret}this.raw=false;this.test={conditions:{}};this.simulatedAt=null;this.draw()}
 templates(){return [...defaults.filter(t=>!this.db.deleted.includes(t.id)&&!this.db.templates.some(x=>x.id===t.id)),...this.db.templates]}
 async report(fn){try{await fn()}catch(e){alert(e.message||String(e))}}
 draw(){
 const db=this.db,p=this.page,d=this.draft,acts=this.actions=[],self=this
 let filterRules
 const act=fn=>acts.push(fn)-1
 const button=(label,fn,hot=false)=>'<button contenteditable=false class="'+(hot?'hot':'')+'" data-click="'+act(fn)+'">'+esc(label)+'</button>'
 const field=(obj,k,t,kind='text',options=null,redraw=false)=>{const value=obj[k]??''
 const a=act(e=>{obj[k]=kind==='checkbox'?e.checked:e.value;if(k==='label')obj.autoLabel=!e.value.trim();if(redraw){if(k==='scene'){if(!confirm('切换内容并应用对应模板？将覆盖当前正文和触发设置。')){obj[k]=value;this.draw();return}let n=clone(defaults[+obj[k]]);Object.assign(obj,{...n,id:obj.id,name:obj.name||n.name,people:obj.people,accounts:obj.accounts,on:obj.on});delete obj.sources;delete obj.jinja;delete obj.matchPerson;this.pick=0;this.cooldowns={};this.test={conditions:{}};this.variable=null}if(k==='mode')this.test={conditions:{}};if(k==='preset'&&obj.preset!=='custom'){obj.host=obj.preset;obj.tls=obj.host==='smtp.qq.com'||obj.host==='smtp.163.com'||obj.host==='smtp.126.com'?'ssl':'starttls';obj.port=obj.tls==='ssl'?465:587}if(k==='entity')obj.field='';if(k==='kind'){delete obj.secret;delete obj.configured}self.draw()}})
 const attr=' data-change="'+a+'" '
 if(options)return '<label>'+esc(t)+'<select'+attr+'>'+Object.entries(options).map(([v,n])=>'<option value="'+esc(v)+'" '+(String(value)===v?'selected':'')+'>'+esc(n)+'</option>').join('')+'</select></label>'
 return '<label>'+(kind==='checkbox'?'':esc(t))+'<input '+attr+'type="'+kind+'" autocomplete="off" '+(kind==='checkbox'?(value?'checked':''):'value="'+esc(value)+'"')+'>'+(kind==='checkbox'?esc(t):'')+'</label>'}
 const f=(k,t,kind,opts,redraw)=>field(d,k,t,kind,opts,redraw)
 const select=(obj,k,t,opts)=>field(obj,k,t,'text',opts,true)
 const multi=(obj,k,list)=>list.map(v=>'<label><input type=checkbox '+(obj[k].includes(v.id)?'checked':'')+' data-change="'+act(e=>{obj[k]=e.checked?[...obj[k],v.id]:obj[k].filter(i=>i!==v.id);this.livePreview()})+'">'+esc(v.name)+'</label>').join('')||'<small>请先创建对应项目</small>'
 const states=this.h.states
 const source=(x)=>{let s=states[x.entity],attrs=Object.keys(s?.attributes||{});if(x.field&&!attrs.includes(x.field))attrs.push(x.field)
 return '<small>'+esc(s?.attributes.friendly_name)+' · '+esc(s?.attributes.unit_of_measurement)+' · '+esc(s?.last_updated)+'</small><label>实体 · 输入名称或 ID 检索<input list=entities value="'+esc(x.entity)+'" data-source="'+act(e=>{const oldName=states[x.entity]?.attributes.friendly_name||x.entity;const auto=x.autoLabel??(!x.label||x.label===oldName||x.label===x.entity);x.entity=e.value.trim();if("label" in x){x.autoLabel=auto;if(auto)x.label=states[x.entity]?.attributes.friendly_name||x.entity;else if(x.label)alert('已保留自定义显示名称「'+x.label+'」，请核对是否与新实体一致。')}if(!owns(states[x.entity]?.attributes||{},x.field))x.field='';this.draw()})+'"></label>'+select(x,'field','状态或属性',{'':'主状态',...Object.fromEntries(attrs.map(k=>[k,k+' · '+String(s?.attributes[k]??'').slice(0,48)]))})+'<p data-state="'+esc(x.entity)+'" data-attr="'+esc(x.field)+'"></p>'}
 const condition=(x,main)=>source(x)+select(x,'op',main?'触发条件':'比较方式',main?{changed:'发生变化',...opNames,from:'从指定值变为',offline:'离线',online:'恢复'}:{...opNames,eq:'等于',ne:'不等于'})+(x.op==='from'?field(x,'old','原值'):'')+(!['changed','offline','online'].includes(x.op)?(field(x,'value',x.op==='range'?'下限':'目标值').replace('<input ','<input list=statesList ')):'')+(x.op==='range'?field(x,'high','上限','number'):'')
 const testSend=async(x,respect=false)=>{let source;if(x.mode==='state'&&x.sources?.length>1){let s=x.sources[Number(prompt('选择试发来源编号\n'+x.sources.map((a,i)=>(i+1)+' '+a.label+' '+a.entity).join('\n')))-1];if(!s)return;source=[s.entity,s.field||""]}let after,before
 if(x.mode==='state'){
 const s=source?x.sources.find(v=>v.entity===source[0]&&(v.field||'')===source[1]):x.sources?.[0]||x
 const live=states[s.entity],value=s.field?live?.attributes[s.field]:live?.state
 after=prompt('试发变化后 · '+(s.label||s.entity)+' / '+(s.field||'主状态')+'（默认当前值，可修改）',String(value??''));if(after===null)return
 if(!after.trim())throw Error('请填写试发状态')
 if([s.own?s.title:x.title,s.own?s.body:x.body].some(t=>t?.includes('变化前'))){before=prompt('请填写试发变化前的值',String(s.old??''));if(before===null)return;if(!before.trim())throw Error('请填写变化前的值')}
 }
 if(!confirm('将向已保存规则的真实接收人发送消息，是否继续？'))return;const result=await this.rpc('send',{id:x.id,respect,source,after,before});alert(result.join('\n'));await this.load()}
 const createRule=template=>{
 this.page='rules'
 this.ruleQuery=''
 this.selected.clear()
 const source=template??defaults[6]
 this.edit({...source,id:id(),name:template?.name??'',on:false,accounts:[],people:[]},false,
 template?'从模板创建 · '+template.name:'新建通知')
 }
 const save=async()=>{const next=clone(db),list=next[p];if(!d.name.trim())throw Error('请填写名称');if(list.some(x=>x.id!==d.id&&x.name===d.name))throw Error('名称重复');if(p==='people'&&!d.accounts.length)throw Error('请选择账号');if(p==='groups'&&!d.members.length)throw Error('请选择成员');if(p==='accounts'&&d.kind==='push'&&d.secret){const tokens=[...new Set(d.secret.split(/[,;，；\s]+/).filter(Boolean))];if(tokens.length===0)throw Error('请填写有效的 Token');if(tokens.length===1)d.secret=tokens[0];if(tokens.length>1){if(list.some(a=>a.id===d.id))throw Error('批量导入请使用新增账号');tokens.forEach((secret,i)=>list.push({...d,id:id(),name:d.name+' '+(i+1),secret}));await this.commit(next);return}}const i=list.findIndex(x=>x.id===d.id);if(i<0)list.push(d);else list[i]=d;await this.commit(next)}
 const ops=x=>(p==='accounts'&&x.kind==='mail'?button('测试连接',async()=>{await this.rpc('connect',{id:x.id});alert('SMTP 连接成功')}):'')+(p==='accounts'&&x.on?button('测试发送',async()=>{let to=x.kind==='mail'?prompt('测试收件邮箱'):'';if(to===null||!confirm('确认使用 '+x.name+' 发送真实测试通知？'))return;this.db=await this.rpc('test_account',{id:x.id,to});this.draw();alert('已提交') }):'')+(p==='rules'?button('规则 ID',()=>prompt('自动化动作 ch_notify.send_rule 使用此 ID',x.id)):'')+button('编辑',()=>this.edit(x))+button('复制',()=>this.edit(x,true))+button('删除',async()=>{let refs=[...db.rules,...db.groups,...db.people].filter(y=>[...(y.accounts||[]),...(y.people||[]),...(y.members||[])].includes(x.id));if(refs.length)throw Error('请先解除引用：'+refs.map(y=>y.name).join('、'));let built=p==='templates'&&defaults.some(y=>y.id===x.id);if(!confirm('删除 '+x.name+'？'+(built?'可恢复原始模板。':'删除后无法恢复。')))return;let n=clone(db);n[p]=n[p].filter(y=>y.id!==x.id);if(built)n.deleted.push(x.id);await this.commit(n)})
const checkRow=x=>'<input type="checkbox" aria-label="选择 '+esc(x.name)+'" data-change="'+act(e=>{if(e.checked)this.selected.add(x.id);else this.selected.delete(x.id);if(filterRules)filterRules();else this.draw()})+'" '+(this.selected.has(x.id)?'checked':'')+'>'
const history=filters=>{this.filters=filters;this.go('history')}
const detail=x=>alert([x.name,x.time,x.route,x.display||"",x.reason,x.triggered||x.time,(x.before||'—')+' → '+(x.after||'—'),x.status+' · '+x.tries+' 次',x.body||'未记录正文'].join('\n'))
const desc=x=>x.mode==='state'&&'sources' in x&&!x.sources?.length?'缺少触发来源，请编辑修复':[modes[x.mode],x.mode==='state'?x.sources?.map(s=>[s.label,s.entity,s.field,opNames[s.op]||s.op,s.value].join(" ")).join(" 或 ")||[x.entity,x.field,opNames[x.op]||({changed:'变化',offline:'离线',online:'恢复',from:'指定转换'})[x.op],x.value].join(' '):x.mode==='time'?({daily:'每天',weekly:'每周'+x.days.map(i=>'一二三四五六日'[i]).join('、'),monthly:'每月'+x.day+'日',once:x.date})[x.freq]+' '+x.time:x.mode==='interval'?x.interval+({hour:'小时',day:'天',min:'分钟'})[x.unit]:x.mode==='event'?x.event:'',...db.people.concat(db.groups,db.accounts).filter(a=>x.people.concat(x.accounts).includes(a.id)).map(a=>a.name)].join(' · ')
let body=''
 if(p==='home'){
 const date=new Intl.DateTimeFormat('sv-SE',{timeZone:this.h.config?.time_zone,year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())
 let today=db.history.filter(x=>x.time.slice(0,10)===date)
 body='<section class=hero><strong>家庭通知概览</strong><p>'+db.rules.filter(x=>x.on).length+' 条启用规则</p>'+button('＋ 新建通知',()=>createRule(),true)+button('浏览模板',()=>this.go('templates'))+'</section>'+grid([['今日提交',today.length],['接口接受',today.filter(x=>x.status==='已提交').length],['今日失败',today.filter(x=>x.status!=='已提交'&&x.status!=='发送结果未知').length],['渠道账号',db.accounts.length]].map(([n,v],i)=>box(n,button(v+' · 查看',()=>i===3?this.go('accounts'):history({from:date,to:date,status:['','ok','fail'][i]})))).join(''))+box('今日渠道分布',Object.entries(kinds).map(([k,n])=>{let count=today.filter(x=>x.channel===k).length;return row(n,count+' 次','<meter max='+Math.max(1,today.length)+' value='+count+'></meter>')}).join('')+button('管理规则',()=>this.go('rules'))+button('配置接收人',()=>this.go('people')))+box('最近发送',db.history.slice(0,6).map(x=>row(x.name,x.time+' · '+x.route+' · '+x.status,button('详情',()=>detail(x)))).join('')+button('全部记录',()=>history({})))
 }else if(p==='settings'){
 let g=this.settings??=clone(db.settings)
 const checkMute=()=>{if(g.mute&&(!g.start||!g.end||g.start===g.end))throw Error('免打扰起止时间必须完整且不同')}
 body=box('发送策略',field(g,'retry','失败后重试次数（0–5）','number')+field(g,'mute','开启免打扰','checkbox')+field(g,'start','开始','time')+field(g,'end','结束','time')+field(g,'guard','启动期间过滤旧事件','checkbox')+field(g,'body','记录新消息正文（可能包含隐私）','checkbox')+field(g,'keep','保留天数 · 最多 2000 条','text',{7:7,15:15,30:30,90:90})+field(this,'testTime','模拟时刻','time')+button('测试策略',()=>{checkMute();let t=this.testTime;if(!t)throw Error('请选择时刻');alert((g.mute&&(g.start<g.end?t>=g.start&&t<g.end:t>=g.start||t<g.end)?'免打扰拦截':'允许发送')+' · 重试 '+g.retry+' 次')})+button('保存设置',async()=>{checkMute();await this.commit({...db,settings:g});alert('已保存')},true))+box('配置备份','<p>完整恢复可使用 HA 备份。导出的配置不包含密钥和记录。</p>'+button('导出脱敏配置',()=>this.download(JSON.stringify({...db,schema:'notify-center-2',history:[]},null,2),'notify.json'))+button('恢复本版配置',()=>this.restore()))
 }else if(p==='history'){
 let h=this.filters
 const pickMany=()=>{this.selected=new Set(list.map(x=>x.id));this.draw()}
 let list=db.history.filter(x=>(!h.channel||x.channel===h.channel)&&(!h.rule||x.rule===h.rule)&&(!h.from||x.time.slice(0,10)>=h.from)&&(!h.to||x.time.slice(0,10)<=h.to)&&(!h.status||(x.status==='已提交'?'ok':x.status==='发送结果未知'?'unknown':'fail')===h.status)&&(!h.route||x.route===h.route))
 let picked=list.filter(x=>this.selected.has(x.id))
 const csv=items=>this.download('\ufeff'+[['时间','规则','发送路径','结果','尝试','正文'],...items.map(x=>[x.time,x.name,x.route,x.status,x.tries,x.body])].map(line=>line.map(s=>'"'+String(s).replace(/^[=+@-]/,m=>"'"+m).replaceAll('"','""')+'"').join(',')).join('\r\n'),'notify.csv')
 const clear=async items=>{if(!items.length||!confirm('永久清理 '+items.length+' 条记录？'))return;if(confirm('清理前导出 CSV？'))csv(items);this.db=await this.rpc('delete',{ids:items.map(x=>x.id)});this.selected.clear();this.draw()}
 body=box('记录筛选',grid(field(h,'from','开始','date')+field(h,'to','结束','date')+select(h,'channel','渠道',{'':'全部',...kinds})+select(h,'rule','通知规则',{'':'全部',...Object.fromEntries(db.rules.map(r=>[r.id,r.name]))})+select(h,'route','发送路径',{'':'全部',...Object.fromEntries(db.history.map(x=>[x.route,x.route]))})+select(h,'status','状态',{'':'全部',ok:'已提交',fail:'失败',unknown:'发送结果未知'}))+button('查询 / 刷新',()=>this.load())+button('重置',()=>{this.filters={};this.selected.clear();this.draw()})+button('导出结果',()=>csv(list))+button('全选',pickMany)+button("取消全选",()=>{this.selected.clear();this.draw()})+button('导出所选',()=>csv(picked))+button('清理结果',()=>clear(list))+button('删除所选 '+picked.length,()=>clear(picked)))+box('发送记录 · '+list.length,list.map(x=>row(x.name,x.time+' · '+x.route+' · '+x.status,checkRow(x)+button('详情',()=>detail(x))+(x.rule&&x.status!=='已提交'?button(x.status==='发送结果未知'?'手动重试':'重试失败项',async()=>{if(confirm(x.status==='发送结果未知'?'原消息可能已经送达，继续重试可能重复发送，是否继续？':'保留原事件人员、时间和状态，按当前模板读取关联数据，仅向已核实的原路径重试？')){alert((await this.rpc('retry',{id:x.id})).join('\n'));await this.load()}}):'')+button('删除',()=>clear([x])))).join(''))
 }else if(!d){
 const items=p==='templates'?this.templates():db[p]
 const blank={id:id(),name:'',on:true,kind:'push',format:'txt',tls:'starttls',port:587,accounts:[],members:[]}
 body=(['people','groups'].includes(p)?button('接收人管理',()=>this.go('people'),p==='people')+button('群组管理',()=>this.go('groups'),p==='groups'):'')+button(p==='rules'?'＋ 新建通知':'＋ 新增',()=>p==='rules'?createRule():this.edit(p==='templates'?{...defaults[6],id:id(),name:''}:blank),true)
 if(p==='rules'){
 const labels=items.map(x=>[x.name,desc(x)].join(' ').toLowerCase())
 let visible=items
 filterRules=()=>{
 const query=(this.ruleQuery||'').trim().toLowerCase()
 const rows=this.root.querySelectorAll('.row')
 visible=items.filter((x,i)=>{
 const show=labels[i].includes(query)
 rows[i].style.display=show?'':'none'
 rows[i].querySelector('input[type=checkbox]').checked=show&&this.selected.has(x.id)
 return show
 })
 const count=visible.filter(x=>this.selected.has(x.id)).length
 this.q('#ruleActions button:last-of-type').textContent='删除所选 '+count
 this.q('#ruleActions small').textContent='仅选择当前搜索结果 · 已选 '+count+' 条'
 this.q('section h2').textContent='通知规则 · '+visible.length
 }
 const removeChosen=async()=>{
 const chosen=visible.filter(x=>this.selected.has(x.id))
 if(!chosen.length)throw Error('请先选择通知规则')
 if(!confirm('确认删除选中的 '+chosen.length+' 条规则？\n'+chosen.map(x=>x.name).join('\n')))return
 if(chosen.length>1&&!confirm('再次确认：永久删除 '+chosen.length+' 条规则，其中 '+chosen.filter(x=>x.on).length+' 条已启用。发送记录保留。'))return
 const ids=new Set(chosen.map(x=>x.id))
 await this.commit({...db,rules:db.rules.filter(x=>!ids.has(x.id))})
 }
 body+=button('从模板创建',()=>this.go('templates'))+'<input id="searchRules" placeholder="搜索规则" value="'+esc(this.ruleQuery)+'"><span id="ruleActions">'+button('全选',()=>{this.selected=new Set(visible.map(x=>x.id));filterRules()})+button('取消全选',()=>{this.selected.clear();filterRules()})+button('删除所选 0',removeChosen)+'<small></small></span>'
 }
 if(p==='templates')body+=defaults.filter(x=>db.deleted.includes(x.id)).map(x=>button('恢复 · '+x.name,()=>this.commit({...db,deleted:db.deleted.filter(i=>i!==x.id)}))).join('')
 body+=box((p==='groups'?'群组':pages[p])+' · '+items.length,items.map(x=>row(x.name,p==='accounts'?kinds[x.kind]+(x.on?' · 已启用':' · 停用'):p==='templates'?(x.id.startsWith('default')?'默认':'自建'):p==='rules'?desc(x)+(x.on?' · 已启用':' · 停用'):p==='people'?x.accounts.length+' 个账号':x.members.length+' 位成员',(p==='templates'?button('使用模板',()=>createRule(x),true):p==='rules'?checkRow(x)+button(x.on?'停用':'启用',()=>{let n=clone(db);n.rules.find(y=>y.id===x.id).on=!x.on;return this.commit(n)})+button('发送记录',()=>history({rule:x.id}))+button('直接试发',()=>testSend(x)):'')+ops(x))).join(''))
 if(p==='accounts')body+='<p>直接调用 notify.ch_notify_pushplus 将发给全部已启用的微信账号。通知规则按选择的路径发送。钉钉、企业微信、飞书、图片等预留。</p>'
 }else{
 let content=f('name','名称')
 if(p==='accounts'){
 content+=select(d,'kind','渠道',kinds)+f('on','启用','checkbox')
 if(d.kind==='push')content+=f('secret',d.configured?'Token（留空保留）':'Token（批量添加用逗号或分号分隔）','password')+f('topic','群组编号')+select(d,'format','格式',{txt:'纯文本',html:'HTML',markdown:'Markdown'})
 if(d.kind==='mail')content+=select(d,'preset','邮箱服务',{custom:'自定义','smtp.qq.com':'QQ','smtp.163.com':'163','smtp.126.com':'126','smtp.gmail.com':'Gmail','smtp.office365.com':'Microsoft 365'})+f('display','发件人名称')+f('host','SMTP 服务器')+f('port','端口','number')+select(d,'tls','安全连接',{ssl:'SSL/TLS',starttls:'STARTTLS'})+f('sender','发件地址')+f('user','登录名')+f('secret',d.configured?'授权码（留空保留）':'授权码','password')

 if(d.kind==='ha')content+=select(d,'target','通知目标',{'':'请选择',...Object.fromEntries([...Object.keys(states).filter(s=>s.startsWith('notify.')&&s!=='notify.ch_notify_pushplus'),...Object.keys(this.h.services.notify||{}).filter(k=>k!=='send_message').map(k=>'notify.'+k)].map(k=>[k,k]))})
 }else if(p==='people')content+=f('email','收件地址（逗号分隔）')+multi(d,'accounts',db.accounts)
 else if(p==='groups')content+=multi(d,'members',db.people)
 else {
 content+=select(d,'scene','通知场景',Object.fromEntries(defaults.map((x,i)=>[i,x.name])))+(+d.scene===3?f('refresh','发送前主动更新绑定实体','checkbox'):'')+((+d.scene===1&&d.bindings.人员)||d.matchPerson?f('matchPerson','仅匹配指定人员（按人员变量映射后的姓名，留空不限）'):'')+select(d,'mode','触发方式',modes)
let current=d,choices=''
if(d.matchPerson&&!d.bindings.人员?.entity)content+='<p>指定人员筛选缺少人员变量。请重新绑定或清空筛选条件。</p>'+button('绑定人员变量',()=>bind('人员'))
if(d.mode==='state'){
 const fresh=()=>({entity:'',field:'',label:'',op:d.op,value:d.value,hold:d.hold})
 if('sources' in d&&!d.sources?.length){d.sources=[fresh()];this.pick=0;content+='<p>当前规则缺少触发来源，请重新选择实体。</p>'}
 d.sources??=[{...fresh(),entity:d.entity,field:d.field||'',label:states[d.entity]?.attributes.friendly_name||d.entity||'',old:d.old,high:d.high}]
 const choose=i=>{this.pick=Number(i);this.test={conditions:{}};this.draw()}
 current=d.sources[this.pick]
 const names=d.sources.map((s,i)=>(i+1)+' · '+(s.label||s.entity||'待设置'))
 choices='<label>模拟来源<select data-change="'+act(e=>choose(e.value))+'">'+names.map((n,i)=>'<option value="'+i+'" '+(i===this.pick?'selected':'')+'>'+esc(n)+'</option>').join('')+'</select></label>'
 content+='<h2>触发来源 · 任一满足</h2>'+names.map((n,i)=>button(n,()=>choose(i),i===this.pick)).join('')+
 (+d.scene===1?'<p>每位人员请选择对应的开门反馈实体。门锁总状态无法识别人员，建议仅用于普通状态提醒。</p>':'')+button('＋ 添加触发实体',()=>{let {field,op,value,hold,old,high}=current;d.sources.push({...fresh(),field,op,value,hold,old,high});choose(d.sources.length-1)})+
 (names.length>1?button('删除当前来源',()=>{if(confirm('删除此来源及其独立内容？')){d.sources.splice(this.pick,1);choose(0)}}):'')+
 condition(current,true)+field(current,'hold','持续秒数','number')+field(current,'label','显示名称（可包含表情）')+'<p>{姓名} 和 {名称} 取自本次触发来源的显示名称。</p>'+field(current,'own','使用独立标题和正文','checkbox',null,true)
 if(current.own){current.title??=d.title;current.body??=d.body}
}
 if(d.mode==='time')content+=select(d,'freq','重复',{daily:'每天',weekly:'每周',monthly:'每月',once:'指定日期'})+(d.freq==='weekly'?multi(d,'days',[...'一二三四五六日'].map((v,i)=>({id:i,name:'星期'+v}))):d.freq==='monthly'?f('day','每月日期','number'):d.freq==='once'?f('date','执行日期','date'):'')+f('time','执行时间','time')
 if(d.mode==='interval')content+=f('start','首次执行时间','datetime-local')+f('interval','间隔','number')+select(d,'unit','单位',{min:'分钟',hour:'小时',day:'天'})
 if(d.mode==='event')content+=f('event','事件类型')+f('field','提取事件数据字段')
 content+=f('cool','冷却秒数','number')+f('delay','延迟读取秒数','number')+'<small>持续秒数要求状态保持不变。延迟读取会保留触发瞬间的值，等待其他信息更新。短时开门反馈请将持续秒数设为 0。</small>'+f('urgent','绕过免打扰','checkbox')+select(d,'logic','附加条件',{all:'全部满足',any:'任一满足'})+d.conditions.map((x,i)=>box('条件 '+(i+1),condition(x,false)+button('移除',()=>{d.conditions.splice(i,1);this.draw()}))).join('')+button('＋ 添加条件',()=>{d.conditions.push({entity:'',field:'',op:'eq',value:'on'});this.draw()})
 const vars=[...new Set([...systems,...Object.keys(d.bindings),...[...[d,...(d.mode==='state'?d.sources.filter(s=>s.own):[])].map(x=>x.title+' '+x.body).join(' ').matchAll(/(?<!\{)\{([^{}]+)\}(?!\})/g)].map(m=>m[1])])]
 const bind=k=>{if(!owns(d.bindings,k)&&systems.includes(k))return alert('系统变量，由触发时的上下文提供');this.variable=k;if(!owns(d.bindings,k))Object.defineProperty(d.bindings,k,{enumerable:true,writable:true,configurable:true,value:null});d.bindings[k]??={entity:'',field:''};this.draw();this.q('#binding')?.scrollIntoView()}
 const chip=(k,fn)=>'<button draggable="true" data-var="'+esc(k)+'" contenteditable="false" class="tag c'+(vars.indexOf(k)%4)+'" data-click="'+act(fn)+'">{'+esc(k)+'}</button>'
 const editor=(k,t,obj=d)=>{let uid=(obj===d?"":"own")+k;let rich=this.supportsRich&&!this.raw&&!d.jinja
 const insert=v=>{let e=this.q('#'+uid);if(rich){let range=this.cursor;if(range&&e.contains(range.commonAncestorContainer)){range.deleteContents();range.insertNode(document.createTextNode('{'+v+'}'));obj[k]=e.innerText}else obj[k]+='{'+v+'}'}else{e.setRangeText(d.jinja?'{{ '+v+' }}':'{'+v+'}',e.selectionStart,e.selectionEnd,'end');obj[k]=e.value}this.draw()}
 let content=rich?'<div class=rich id="'+uid+'" contenteditable="plaintext-only" data-change="'+act(e=>{obj[k]=e.innerText})+'">'+esc(obj[k]).replace(/(?<!\{)\{([^{}]+)\}(?!\})/g,(s,v)=>vars.includes(v)?chip(v,()=>bind(v)):s)+'</div>':'<textarea id="'+uid+'" style="height:'+(k==='title'?54:144)+'px" data-change="'+act(e=>{obj[k]=e.value;this.livePreview()})+'">'+esc(obj[k])+'</textarea>'
 return '<h2>'+t+'</h2><div class=chips>'+vars.map(v=>chip(v,()=>insert(v))).join('')+'</div>'+content}
 let message=(this.supportsRich?button('彩色标签',()=>{this.raw=false;d.jinja=false;this.draw()},!this.raw&&!d.jinja):'<p>当前浏览器对彩色标签编辑支持有限，已切换至原始变量模式。</p>')+button('原始变量',()=>{this.raw=true;this.draw()},!this.supportsRich||this.raw||d.jinja)+editor('title','通知标题')+editor('body','通知正文')+f('jinja','高级 Jinja2（使用双花括号）','checkbox',null,true)
 if(current.own&&current!==d)message+=box('独立内容 · '+esc(current.label),editor('title','独立标题',current)+editor('body','独立正文',current))
 message+=button('还原示例文案',()=>{if(confirm('覆盖公共标题和正文并使用彩色标签？')){[d.title,d.body]=examples[d.scene??6];this.raw=d.jinja=false;this.draw()}})
 content+='</section><section id=information><h2>02 信息来源</h2><p>点击变量选择实体，主状态和各项属性可分别绑定。</p>'+vars.filter(k=>!systems.includes(k)||owns(d.bindings,k)).map(k=>{let item=d.bindings[k];return row(item?.entity||'未绑定',item?.field||'主状态',chip(k,()=>bind(k))+(item?button('重命名',()=>{
 let n=prompt('变量名称',k)?.trim();if(!n||n===k)return
 if(!/^[\w\u4e00-\u9fff]+$/.test(n)||vars.includes(n)||n in Object.prototype||d.jinja||k==='人员'&&d.matchPerson)return alert('请检查变量名。高级模板和人员筛选引用需手动修改。')
 for(let m of [d,...(d.sources||[])])for(let key of ['title','body'])if(m[key])m[key]=m[key].split('{'+k+'}').join('{'+n+'}')
 d.bindings[n]=item;delete d.bindings[k];this.variable=n;this.draw()
 })+'<span data-state="'+esc(item.entity)+'" data-attr="'+esc(item.field)+'"></span>':''))}).join('')+button('新增变量',()=>{let n=prompt('变量名称');if(n&&/^[\w\u4e00-\u9fff]+$/.test(n))bind(n)})
 let v=this.variable,b=d.bindings[v]
 if(v&&b)content+='<div id=binding>'+box(v,source(b)+field(b,'unit','显示单位')+field(b,'digits','小数位数','number')+field(b,'fallback','空值替换（留空隐藏整行）')+'<label>状态映射 · 每行 原值=显示文字<textarea data-change="'+act(e=>b.mapping=e.value)+'">'+esc(b.mapping)+'</textarea></label>'+button('完成绑定',()=>{this.variable=null;this.draw()})+button('移除绑定',()=>{const clearPerson=v==='人员'&&!!d.matchPerson
 if(!confirm((clearPerson?'此操作将同时取消指定人员筛选，保存后通知不再受该人员限制。\n':'')+(d.jinja?'移除后请手动修改高级模板，继续？':'移除绑定并一并移除公共和独立文案中的对应标签？')))return;if(clearPerson){delete d.matchPerson;this.test={conditions:{}};this.cooldowns={}}if(!d.jinja)for(let m of [d,...(d.sources||[])])for(let key of ['title','body'])if(m[key])m[key]=m[key].split('{'+v+'}').join('');delete d.bindings[v];this.variable=null;this.draw()}))+'</div>'
message+=box('实时预览',choices+button('查看信息来源',()=>this.q('#information').scrollIntoView())+select(this.test,'channel','预览渠道',kinds)+button('模拟测试',()=>this.simulate(),true)+'<pre id=preview></pre>')+box('触发验证',(d.mode==='state'?field(this.test,'before','变化前')+field(this.test,'after','变化后')+field(this.test,'elapsed','已持续秒数','number'):d.mode==='event'?field(this.test,'event','模拟事件'):'')+field(this.test,'clock','验证时间','datetime-local')+d.conditions.map((q,i)=>field(this.test.conditions,i,'模拟 '+q.entity+'（留空用当前值）')).join('')+field(this.test,'startup','启动旧事件','checkbox')+button('验证触发',()=>this.preview('verify'))+button('按条件模拟发送',()=>this.preview('dry'))+button('重置测试',()=>{this.test={conditions:{}};this.cooldowns={};this.draw()})+'<div id=next></div><p id=verdict></p>')
 if(p==='rules')message+=box('04 接收设置 · 接收人与群组',multi(d,'people',[...db.people,...db.groups]))+box('发送账号',multi(d,'accounts',db.accounts)+f('on','启用自动通知','checkbox')+'<p>新规则默认停用。试发请先保存，在规则列表选择直接试发。</p>')
 content='<div class=split>'+box('01 触发条件',content)+box('03 通知内容',message)+'</div><datalist id=statesList>'+[...new Set(['on','off','unavailable','unknown',...(states[current.entity]?.attributes.options||[]),states[current.entity]?.state].filter(Boolean))].map(v=>'<option value="'+esc(v)+'"></option>').join('')+'</datalist><datalist id=entities>'+Object.entries(states).map(([k,s])=>'<option value="'+esc(k)+'">'+esc(s.attributes.friendly_name)+'</option>').join('')+'</datalist>'
 }
 const form=content+button('保存',save,true)+button('取消',()=>this.go(p))
 body=p==='rules'?'<section>'+form+'</section>':box('编辑 · '+pages[p],form)
 }
 this.root.innerHTML='<link rel=stylesheet href="/ch_notify_static/ui.css"><main><header><ha-menu-button></ha-menu-button><img src="/ch_notify_static/icon.png" width=52 height=52><strong>Notify 2.1.3 · 家庭通知中心</strong><span class=grow></span>'+button('明暗切换',()=>this.toggleAttribute('dark'))+'</header><nav>'+Object.entries(pages).map(([k,n])=>button(n,()=>this.go(k),(p==='groups'?'people':p)===k)).join('')+'</nav><h1'+(d&&p==='rules'?' style="overflow-wrap:anywhere"':'')+'>'+(p==='groups'?'接收人与群组':d&&p==='rules'?esc(this.ruleHeading):pages[p])+'</h1>'+(db.warnings?.length?'<section><b>旧配置待核对 · 其他项目仍可保存</b><p>'+db.warnings.map(esc).join('<br>')+'</p></section>':'')+body+'</main>'
 this.q('ha-menu-button').hass=this.h
 this.q('link').onload=()=>this.refresh()
 this.root.querySelectorAll('[data-click]').forEach(e=>e.onclick=()=>this.report(()=>acts[e.dataset.click]()))
 this.root.querySelectorAll('[data-change]').forEach(e=>{const event=e.tagName==='SELECT'||e.type==='checkbox'||(p==='history'&&e.type==='date')?'onchange':'oninput';e[event]=()=>{if(this.q('#verdict'))delete this.q('#verdict').dataset.manual;acts[e.dataset.change](e);if(p==="history"&&e.type==="date")this.draw();this.livePreview()}})
 this.root.querySelectorAll('.rich').forEach(e=>{e.onmouseup=e.onkeyup=()=>{let sel=this.root.getSelection?.()||getSelection();if(sel.rangeCount)this.cursor=sel.getRangeAt(0).cloneRange()}})
 this.root.querySelectorAll('[data-source]').forEach(e=>e.onchange=()=>acts[e.dataset.source](e))
 this.root.querySelectorAll('[data-var]').forEach(el=>el.ondragstart=e=>e.dataTransfer.setData('text/plain',d.jinja?'{{ '+el.dataset.var+' }}':'{'+el.dataset.var+'}'))
 if(filterRules){
 const search=this.q('#searchRules')
 let composing=false
 const update=()=>{
 if(search.value===(this.ruleQuery||''))return
 this.ruleQuery=search.value
 this.selected.clear()
 filterRules()
 }
 search.addEventListener('compositionstart',()=>{composing=true})
 search.addEventListener('compositionend',()=>{composing=false;update()})
 search.oninput=e=>{if(!composing&&!e.isComposing)update()}
 filterRules()
 }
 this.refresh();this.livePreview()
 }
 livePreview(){clearTimeout(this.timer);if(this.q('#preview')&&!this.draft.jinja)this.timer=setTimeout(()=>this.preview(),450)}
 simulate(){let r=this.draft,d=r.mode==='state'?r.sources[this.pick]:r;this.test.sample=true
 const state=this.h.states[d.entity],live=d.field?state?.attributes[d.field]:state?.state
 const target=String(d.value??'on'),other=target==='on'?'off':'on',n=Number(target)
 let pair={
 eq:[other,target],ne:[target,other],from:[d.old,target],online:['unavailable','on'],offline:['on','unavailable'],
 gt:[n,n+1],ge:[n-1,n],lt:[n,n-1],le:[n+1,n],range:[n-1,n],
 changed:[live??'off',live==='on'?'off':'on']
 }[d.op]||['off','on']
 ;[this.test.before,this.test.after]=pair.map(String)
 this.test.elapsed=d.hold||0;this.test.event=d.event;this.draw();return this.preview('verify')}
 async preview(action){if(action)clearTimeout(this.timer);let n=this.q('#preview');if(!n)return;n.style.borderLeft='4px solid '+({mail:'#478bea',ha:'#9764dc',push:'#13b684'}[this.test.channel||'push']);n.style.maxWidth=this.test.channel==='ha'?'320px':'100%';let seq=this.seq=(this.seq||0)+1;try{let t=this.test,r=this.draft,s=r.mode==='state'?r.sources[this.pick]:null,source=s?[s.entity,s.field||""]:undefined,key=JSON.stringify(source||r.mode);const a=await this.rpc('preview',{...t,source,rule:this.draft});if(seq!==this.seq||n!==this.q("#preview"))return;let paths=a.paths||[];n.textContent=[(t.sample?'模拟触发 · 关联数据读取实体，未绑定项使用示例 · ':'')+kinds[t.channel||'push'],a.title,a.body,...paths.map(t=>'发送路径 · '+t)].join('\n');let next=this.q('#next');next.replaceChildren();for(let v of a.next){let el=document.createElement('button');el.textContent=v;el.onclick=()=>{t.clock=v.replace(' ','T');this.draw();this.preview('verify')};next.append(el)}
 let why=a.hit===false?'触发条件或持续时间不匹配':a.hit===undefined?'请选择测试时间':a.status||'';let at=t.clock?Date.parse(t.clock):Date.now();if(!why&&this.cooldowns[key]!=null&&at-this.cooldowns[key]<this.draft.cool*1000)why='模拟冷却中';if(action==='dry'&&!why){if(!paths.length||!a.body)why='无有效路径或正文';else this.cooldowns[key]=at}
 if(action||!this.q('#verdict').dataset.manual)this.q('#verdict').textContent=why||(action==='dry'?'已模拟 '+paths.length+' 条路径，未真实发送':'验证通过，未发送');if(action)this.q('#verdict').dataset.manual='1'}catch(e){if(seq===this.seq&&n===this.q('#preview')){n.textContent=e.message;this.q('#verdict').textContent=''}}}
 credential(name){return new Promise(resolve=>{let dlg=document.createElement('dialog');dlg.innerHTML='<form method=dialog><label>重新输入 '+esc(name)+' 的凭据<input type=password autocomplete=new-password></label><button value=cancel>取消</button><button value=ok>使用</button></form>';dlg.onclose=()=>{resolve(dlg.returnValue==='ok'?dlg.querySelector('input').value:'');dlg.remove()};this.root.append(dlg);dlg.showModal()})}
 restore(){let file=document.createElement('input');file.type='file';file.accept='.json';file.onchange=()=>this.report(async()=>{let n=JSON.parse(await file.files[0].text());if(n.schema!=='notify-center-2')throw Error('仅可恢复本版导出文件');if(!confirm('替换本版配置？保留历史记录，恢复的规则默认停用，缺失的凭据需重新填写。'))return;for(let r of n.rules)r.on=false;for(let a of n.accounts){delete a.secret;if((a.kind==='push'||(a.kind==='mail'&&a.user))&&!this.db.accounts.some(o=>o.id===a.id&&o.configured&&['kind','host','port','user','tls'].every(k=>k==='port'?String(o[k])===String(a[k]):o[k]===a[k]))){a.secret=await this.credential(a.name);if(!a.secret)return}}await this.commit({...n,rev:this.db.rev})});file.click()}
 download(s,name){let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([s]));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)}
}
if(!customElements.get('notify-family-panel'))customElements.define('notify-family-panel',FamilyPanel)
