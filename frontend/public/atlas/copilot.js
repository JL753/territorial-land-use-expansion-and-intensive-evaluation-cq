/* Local question classification + exact archive lookups. No outbound prompts. */
const model=AtlasBayes({tokenizer:s=>{
 const a=Array.from(s.replace(/[^\u4e00-\u9fff]/g,''))
 return a.map((x,i)=>x+a[i+1]).slice(0,-1)
}})
const lessons={
 area:['建成类面积是多少','面积有多大','查询面积大小','多少平方公里','用地规模有多少'],
 shift:['变化了多少','建设用地增加还是减少','净增长多少','转入与转出','扩张情况怎么样'],
 rank:['哪些区县最多','排名前五名','谁排第一','位居前列的是谁','面积最大的是哪里'],
 score:['集约利用评价得分','熵权与等权哪个好','权重敏感性排名','集约度是多少','集约利用强度'],
 relation:['能推断全市的扩张规律吗','相关性如何','扩张和集约有关联吗','关联样本有哪些','是否存在因果关系'],
 source:['两种产品为什么不同','数据来源是什么','口径差异','遥感分类有何区别','数据是否可靠']
}
Object.entries(lessons).forEach(([k,qs])=>qs.forEach(q=>model.learn(q,k)))
const countyLookup=new Fuse(D,{keys:['n','c'],threshold:.36,ignoreLocation:true})
let historyQA=[], composeText=''
function classifyQuestion(q){
 if(/因果|相关性|关联|规律|推断|样本/.test(q))return 'relation'
 if(/来源|口径|产品|区别|分类差|可靠|可信|遥感|差异原因/.test(q))return 'source'
 if(/等权|熵权|集约|权重|topsis|得分|评分|评价/i.test(q))return 'score'
 if(/转入|转出|增加|变化|净增|增长|减少|扩张|涨跌|净减/.test(q))return 'shift'
 if(/倒数|后[一二三四五六七八九十\d]|排名|排行|最大|最多|前[一二三四五六七八九十\d]|第[一二三四五六七八九十两\d]|最高|最少|最低|最小/.test(q))return 'rank'
 if(/面积|建成|多少|平方公里|规模/.test(q))return 'area'
 if(!/全市|用地|城区|区县|覆盖|大小|得分|建设|增长|变化|利用|差别|领先|对比|比较/.test(q))return ''
 return model.categorize(q)
}
function rankRequest(q, fallback=5){
 const low=/倒数|后[一二三四五六七八九十两\d]|最少|最小|最低|减少最多/.test(q)
 if(low&&/前[一二三四五六七八九十两\d]|最大|最高|最多/.test(q.replace('减少最多','')))return {error:'请确认需要排名靠前还是靠后的区县。'}
 const m=q.match(/(第|倒数|前|后|最大|最多|最小|最少|最低|最高)(?:的)?(\d+|[一二三四五六七八九十两]+)/)
 const digits='零一二三四五六七八九'
 function number(s){
   if(/^\d+$/.test(s))return Number(s)
   const [t,u]=s.replace('两','二').split('十')
   if(u===undefined)return digits.indexOf(t)
   return (t?digits.indexOf(t):1)*10+(u?digits.indexOf(u):0)
 }
 const count=m?number(m[2]):/最高|最低|最多|最少|最大|最小/.test(q)?1:fallback
 if(count<1||count>D.length)return {error:'请输入 1 至 38 之间的区县数。'}
 return {low,count,offset:m?.[1]==='第'?count-1:0}
}
function rankTitle(low,count,offset){
 return offset?(low?'倒数':'')+'第 '+count+' 名':(low?'由小到大':'由大到小')+' '+count+' 个区县'
}
function queryArchive(raw,priorQA){
 let q=raw.trim(), found=D.map(d=>({d,at:q.includes(d.c)?q.indexOf(d.c):q.indexOf(d.n==='忠县'?d.n:d.n.slice(0,2))})).filter(a=>a.at>=0).sort((a,b)=>a.at-b.at).map(a=>a.d)
 let ys=(q.match(/(?:19|20)\d{2}/g)||[]).map(Number)
 let city=/全市|重庆市|重庆整体|重庆全域|重庆/.test(q)&&!found.length
 let follow=!!priorQA?.kind&&(/那|呢|再|换|它|这个|同年|接着|上年|去年|次年|上一年|下一年/.test(q)||!!found.length||!!ys.length)
 if(!found.length&&!city&&follow&&!/第|倒数|排名|前[五三一二十0-9]|最多|最少|哪些|哪个/.test(q)&&priorQA.pair&&['area','score','shift'].includes(priorQA.kind))found=[...priorQA.pair]
 let subject=found[0]||((follow&&priorQA?.d)||district())
 if(!found.length&&follow&&priorQA?.city)city=true
 let kind=classifyQuestion(q)||(follow?priorQA.kind:'')
 if(kind==='rank'&&follow&&/那|呢/.test(q)&&priorQA.kind==='score')kind='score'
 if(!kind&&(found.length||city||ys.length)&&!/[天气气温]|房价|人口|经济|收入|降水|道路|学校|空气|灯光|地价|预测|政策|规划|GDP/i.test(q))kind='area'
 let y=ys.at(-1)??(follow&&(!classifyQuestion(q)||/那|呢|它|同年|上年|去年|次年|上一年|下一年/.test(q))?priorQA.y:year)
 if(!ys.length&&/上年|去年|上一年/.test(q))y--
 if(!ys.length&&/次年|下一年/.test(q))y++
 let a={q,d:subject,y,city,kind,pair:found.length===2?found:null,refs:[],result:'',map:null}
 const fail=msg=>({...a,kind:'',result:msg,refs:[]})
 if(/天气|房价|温度|人口|多少人|降水|预测|地价|人均|GDP|气温|经济|学校|收入|行政面积|土地总面积|绿地|耕地|常住|房屋|道路|森林|植被|夜间灯光/i.test(q)||!kind)return fail('当前可以核对重庆 38 个区县的建成类面积、年度净变化、集约评价和关联样本。可以试试“万州区 2023 年净变化是多少？”')
 if(!found.length&&!city&&kind!=='relation'&&kind!=='source'&&/[\u4e00-\u9fa5]{2,}(区|县|市)/.test(q.replace(/区县|当前区|哪个区|各区|各县|本区|本县|所有区|哪些区|个区|城区/g,'')))return fail('未匹配到重庆区县。请使用区县全名或从地图中选择。')
 if(ys.length>2||found.length>2)return fail('单次可对照两个区县或两个年份，请缩小查询范围。')
 if(kind==='source'){
  a.refs=[1,2];a.result='IO 2020 年建成类合计 '+fmt(total(2020,0))+' km²，ESA WorldCover 同年为 '+fmt(sum(D.map(d=>d.e[0][6])))+' km²。分类规则、有效覆盖和版本不同，不能把两者的差额解释为实际扩张。遥感建成类也不等于法定建设用地。';return a
 }
 if(kind==='relation'){
  a.refs=[10,13];a.result='2019—2020 年有 3 个匹配区县，Spearman ρ 为 0.50。2021—2022 年有 5 个，ρ 为 −0.20。两个小样本的成员不同，无法据此推断全市规律或因果关系。';return a
 }
 if(/worldcover|ESA/i.test(q)&&kind!=='score')return fail('当前面积查询使用 IO，WorldCover 数据可在研究分析的分类突变专题查看。')
 if(kind==='score'&&!ys.length&&![2020,2021].includes(y)&&!/上年|去年|次年|下一年|上一年/.test(q))a.y=y=2020
 if(kind==='score'&&![2020,2021].includes(y))return fail('完整的 38 区县评价可选 2020 或 2021 年，未用其他年份的分数代替。')
 if(!allYears.includes(y)||ys.some(v=>!allYears.includes(v)))return fail('IO 年度资料覆盖 2017 至 2023 年，超出范围的数值没有归档。')
 if(ys.length===2&&kind!=='area'&&!(kind==='shift'&&ys[1]===ys[0]+1))return fail('请对比两个年份的单期面积，或选择相邻两年的净变化。评价与排名请按单年查询。')
 const label=city?'重庆市':subject.n
 const areas=(d,t)=>city?total(t,0):d.a[t-2017][0]
 if(kind==='score'){
  if(!found.length&&/排名|排行|最高|最低|倒数|第[一二三四五六七八九十两\d]|前[一二三四五六七八九十两\d]|后[一二三四五六七八九十两\d]/.test(q)&&!/相差|差距|变化|敏感/.test(q)){
   const {low,count,offset,error}=rankRequest(q)
   if(error)return fail(error)
   const w=/等权/.test(q)?1:0,list=D.slice().sort((d,e)=>(low?1:-1)*(d.e[y-2020][w]-e.e[y-2020][w])).slice(offset,count)
   a.refs=[(y===2020?3:6)+w];a.d=list[0];a.map=[2,y,list[0].c,w]
   a.result=y+' 年 · '+(w?'等权':'熵权')+' TOPSIS · '+(offset?rankTitle(low,count,offset):(low?'得分最低':'得分最高')+'的 '+count+' 个区县')+'\n'+list.map(d=>d.n+'　'+fmt(d.e[y-2020][w],4)+' 分（第 '+d.e[y-2020][2+w]+' 名）').join('\n')
   return a
  }
  let w=/等权/.test(q)&&!/熵权/.test(q)?1:0
  let n=y===2020?3:6
  a.refs=[n,n+1];a.map=[2,y,subject.c,w]
  let list=city||/最敏感|变化最大|哪些|哪个/.test(q)?D.slice().sort((a,b)=>{let gap=d=>Math.abs(d.e[y-2020][2]-d.e[y-2020][3]);return gap(b)-gap(a)}).slice(0,3):found.length===2?found:[subject]
  a.map[2]=list[0].c;a.d=list[0]
  a.result=y+' 年 · WorldCover · 38 区县'+(city||list.length===3?'，按排名变化幅度列前三。':'。')+'\n'+list.map(d=>{let r=d.e[y-2020];return d.n+'　熵权 '+fmt(r[0],4)+' 分（第 '+r[2]+'），等权 '+fmt(r[1],4)+' 分（第 '+r[3]+'），相差 '+Math.abs(r[2]-r[3])+' 名。'}).join('\n')
  return a
 }
 a.refs=[1];a.map=[kind==='shift'?1:0,y,subject.c,0]
 if(kind==='shift'){
  if(y<2018)return fail('2017 年没有前一期 IO 资料，无法计算相邻净变化。可选择 2018—2023 年。')
  const gain=q.includes('转入'),loss=q.includes('转出')
  if(gain&&loss&&/前|后|第|排名|最多|最少|倒数/.test(q))return fail('请分别查询转入和转出排名。')
  const index=gain&&!loss?2:loss&&!gain?3:1
  a.map[0]=index===1?1:index+1
  let read=d=>{let v=i=>city?total(y,i):d.a[y-2017][i];return (city?'重庆市':d.n)+'　转入 '+fmt(v(2))+'、转出 '+fmt(v(3))+'、净变化 '+fmt(v(1))+' km²。'}
  let list=found.length===2?found:[subject]
  let heading=''
  if(!found.length&&/最多|最少|第[一二三四五六七八九十两\d]|最大|最小|排名|排行|倒数|前[一二三四五六七八九十两\d]|后[一二三四五六七八九十两\d]/.test(q)){
   const {low,count,offset,error}=rankRequest(q,3)
   if(error)return fail(error)
   city=false
   list=D.slice().sort((a,b)=>(low?1:-1)*(a.a[y-2017][index]-b.a[y-2017][index])).slice(offset,count)
   a.map[2]=list[0].c;a.d=list[0]
   heading=' · '+['','净变化','转入面积','转出面积'][index]+rankTitle(low,count,offset)
  }
  a.result=(y-1)+'—'+y+' 年 · 两期共同有效范围'+heading+'\n'+list.map(read).join('\n')
  return a
 }
 const rows=D.slice().sort((a,b)=>b.a[y-2017][0]-a.a[y-2017][0])
 if(kind==='rank'&&!found.length&&!/本区|当前/.test(q)){
  const {low,count,offset,error}=rankRequest(q)
  if(error)return fail(error)
  const list=(low?rows.reverse():rows).slice(offset,count)
  a.result=y+' 年 IO 建成类面积'+rankTitle(low,count,offset)+'\n'+list.map((d,i)=>(offset+i+1)+'. '+d.n+'　'+fmt(d.a[y-2017][0])+' km²').join('\n')
  a.map[2]=list[0].c;a.d=list[0];return a
 }
 if(ys.length===2){
  a.result=(found.length===2?found:[subject]).map(d=>(city?label:d.n)+'　'+ys[0]+' 年 '+fmt(areas(d,ys[0]))+' km²，'+y+' 年 '+fmt(areas(d,y))+' km²。').join('\n')+'\n以上为单期有效像元统计，两期净变化要按共同范围另算。';return a
 }
 a.result=y+' 年 · IO 建成类面积\n'+(found.length===2?found:[subject]).map(d=>(city?label:d.n)+'　'+fmt(areas(d,y))+' km²'+(city?'。':'，全市第 '+(rows.indexOf(d)+1)+'，占 '+fmt(areas(d,y)*100/total(y,0))+'%。')).join('\n')
 if(found.length===2)a.result+='\n两地相差 '+fmt(Math.abs(areas(found[0],y)-areas(found[1],y)))+' km²。'
 return a
}
function botMark(){return '<span class="nova">'+ic('sparkles',28)+'</span>'}
function qaBox(){
 const d=district()
 let qs=[d.n+' '+year+' 年的建成类面积', year+' 年重庆市建成类面积排名前五','对比'+d.n+'和'+(d.c==='500116'?'万州区':'江津区')+' '+year+' 年面积','2020 年重庆市熵权集约得分排名前三','两个产品的面积为什么不同？','能推断全市的扩张规律吗？']
 return `<section class="mind panel"><div class="mindhead"><div class="flex">${botMark()}<div><h2>渝见 AI</h2><small>归档查数 · 可选本地或云端解读</small></div></div>${historyQA.length?btn('新对话','clearQA()','plus'):''}</div>
 <div id="messages" aria-live="polite">${historyQA.length?historyQA.map((a,i)=>`<div class="promptText">${esc(a.q)}</div><article class="response"><b>${ic('sparkles',16)} 渝见</b><p>${esc(a.result)}</p>${a.explanation?'<div class="box">'+esc(a.explanation)+'</div>':''}<div class="tools">${a.map?btn('本地解读','explainResult('+i+',false)','','ref')+btn('云端解读','explainResult('+i+',true)','','ref'):''}${a.refs.map(v=>btn('运行 #'+v,'report('+(v-1)+')','file-text','ref')).join('')}${a.map?btn('在地图打开','fromAnswer('+i+')','map','ref'):''}${a.refs.length?btn('加入草稿','toDraft('+i+')','book-open','ref'):''}${btn('复制','copyQA('+i+',this)','','ref')}</div></article>`).join(''):'<div class="introAI"><strong>从哪个区县开始？</strong><p>查面积、看排名或对比两个区县，回答可联动地图。</p></div>'}</div>
 <div class="suggestions">${qs.map((q,i)=>btn(q,"sendQA('"+q+"')",['map-pin','panels-top-left','chart-column','land-plot','database','network'][i],'suggest')).join('')}</div>
 <form class="compose" onsubmit="event.preventDefault();sendQA(this.elements.ask.value)"><textarea name="ask" rows="2" maxlength="300" aria-label="研究问题" placeholder="试试问「2023 年重庆建成类面积排名前五」" oninput="composeText=this.value" onkeydown="if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();this.form.requestSubmit()}">${esc(composeText)}</textarea><div class="line"><small>${ic('database',14)} 快照 #3　·　${d.n}　·　${year} 年</small><button type="submit" aria-label="发送" class="sendQA">${ic('send-horizontal',18)} 发送</button></div></form></section>`
}
function showQA(){
 if($('#modal').open){quickAsk()}else render()
 let list=$('#messages');if(list)list.scrollTop=list.scrollHeight
 $('.compose textarea')?.focus({preventScroll:true})
}
function sendQA(v){
 const q=v.trim().slice(0,300);if(!q)return
 historyQA.push(queryArchive(q,historyQA.at(-1)))
 if(historyQA.length>35)historyQA.shift()
 composeText='';showQA()
}
function clearQA(){historyQA=[];composeText='';showQA()}
async function explainResult(i,cloud){
 const a=historyQA[i],bridge=atlasBridge
 if(!a?.map||a.loading)return
 const [m,y,,w]=a.map
 const scope=y+' 年 · '+metrics[m]+' · 全市汇总'
 if(cloud&&!window.confirm('仅本次向管理员配置的云端发送 '+scope+'（来源、区县数、最小值、最大值、平均值）。不发送问题、区县明细或历史对话。确认发送？'))return
 a.loading=true
 a.explanation='正在解读 '+scope+'…'
 showQA()
 try{
   const result=await bridge.explain(m,y,w,cloud)
   a.explanation=(cloud?'云端':'本地')+'模型说明 · '+scope+' · 仅供参考\n'+result.text
 }catch(error){a.explanation='解读未完成。'+(error.message||'请检查模型设置。')}
 finally{
   a.loading=false
   if(bridge===atlasBridge&&historyQA.includes(a)&&$('#messages'))showQA()
 }
}
function fromAnswer(i){let answer=historyQA[i],[m,y,c,w]=answer.map;weight=w;goMap(m,y,c,answer.pair?.find(d=>d.c!==c)?.c??null)}
function toDraft(i){
 const a=historyQA[i],k=a.refs[0]
 run=k;openF(28)
 const el=$('#draft'),item=notebooks.get(k)
 const added='\n\n'+a.result+'\n依据　'+a.refs.map(n=>'运行 #'+n).join('、')
 if(!item.ready){item.base=el.value;item.append=(item.append||'')+added;return}
 el.value+=added;edits[k]=el.value;markEdited(k);el.scrollTop=el.scrollHeight
}
async function copyQA(i,el){
 let a=historyQA[i],text=a.result+'\n'+a.refs.map(n=>'运行 #'+n).join('、')
 try{await navigator.clipboard.writeText(text);el.textContent='已复制'}catch{popup('复制回答','<textarea class="entry" rows="7" readonly>'+esc(text)+'</textarea>');$('#modal textarea').select()}
}
function quickAsk(){
 popup('研究对话',qaBox()+actions(jump(27,'完整工作区','expand'),jump(28,'报告草稿')))
 $('#modal').classList.add('drawer','chatDrawer')
 let list=$('#messages');if(list)list.scrollTop=list.scrollHeight
}
