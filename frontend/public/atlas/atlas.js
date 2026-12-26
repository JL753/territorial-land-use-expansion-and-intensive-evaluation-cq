let relief=true
function rail(){
 const names=['研究总览','空间探索','研究分析','数据中心','报告中心','AI 研究助手','系统管理','功能索引']
 const navs=names.map((n,i)=>
 (i===0?'<div class="groupLabel">研究空间</div>':i===5?'<div class="groupLabel">工具与管理</div>':'')+
 '<button title="'+n+'" aria-label="'+n+'" '+(page===i?'class="active" aria-current="page"':'')+' onclick="nav('+i+')">'+ic(i===1?'map':symbols[i],19)+'<span>'+n+'</span>'+(i===7?'<em>33</em>':'')+'</button>').join('')
 return '<aside>'+logo+navs+'<div class="gap"></div><div class="riverArt"></div><div class="sidetail"><b>'+ic('database',15)+' 资料快照 #3</b><small>重庆市 · 38 个区县</small></div></aside>'
}
function masthead(){
 const chooseStyle=styles.map((label,i)=>'<button class="'+eq(i,theme)+'" aria-pressed="'+(i===theme)+'" onclick="styleTo('+i+')">'+ic(['mountain-snow','moon','book-open'][i],16)+label+'</button>').join('')
 return `<header>${btn('导航',"toggleAtlasMenu()",'menu','mobile')}<div class="crumb"><span>${theme?'山城地研':'重庆市'}</span>${ic('chevron-right',14)}<strong>${titles[page]}</strong></div><div class="gap"></div><div class="seg themes">${chooseStyle}</div><div class="gap"></div><button class="searchBox" onclick="search()" aria-label="定位区县" title="搜索区县 (Ctrl + K)">${ic('search',17)}<span>搜索区县和功能</span><kbd>Ctrl K</kbd></button><button class="workspace-link" onclick="workspaceMenu()" title="当前资料库与账户" aria-label="当前资料库与账户">${ic('database',17)}<span>当前资料库</span></button>${btn('图集说明','about()','circle-help','icon')}</header>`
}
function tileSymbol(t){
 if(/净变化|净增加/.test(t))return 'chart-no-axes-combined'
 if(/转入|转出/.test(t))return 'waypoints'
 if(/面积/.test(t))return 'land-plot'
 if(/区县/.test(t))return 'map-pinned'
 if(/统计/.test(t))return 'table-2'
 if(/原件/.test(t))return 'folder-open'
 if(/栅格/.test(t))return 'grid-2x2'
 return 'files'
}
function viewSwitch(){
 return '<div class="seg floater">'+[['二维地图','map'],['三维地形','boxes']].map(([n,k],i)=>'<button aria-pressed="'+(!!i===tilt)+'" class="'+(!!i===tilt?'on':'')+'" onclick="setTilt('+(1-i)+')">'+ic(k,16)+n+'</button>').join('')+'</div>'
}
function relativeRead(d){
 if(wipe||metric!==0)return ''
 const proportion=100*value(d)/total(year,0)
 return '<div class="share">占全市 <b>'+fmt(proportion,2)+'%</b></div>'
}

function toggleAtlasMenu(){
 $('.atlas-host').classList.toggle('menu')
}
function atlasEscape(event) {
 if(!atlasRoot || $('#modal').open)return
 if(event.key.toLowerCase()==='k' && (event.ctrlKey||event.metaKey)){
   event.preventDefault()
   search()
 } else if(event.key==='Escape'){
   $('.atlas-host').classList.remove('menu')
   if(expanded){expanded=false;render()}
 }
}
const workRoutes = [
 ['当前资料库','/?source=live'],['三维空间','/map'],['分析实验室','/analysis'],
 ['数据接入','/data'],['运行报告','/reports'],['AI 工作台','/assistant'],
]
function workspaceMenu(){
 popup('当前资料库与账户',
    tip('图集展示重庆市 2017–2023 年固定成果。以下工具使用本机登录账户的资料和已发布运行，导入与复算不会改动图集。')+
    actions(...workRoutes.map(([label],i)=>btn(label,'openWorkspace('+i+')')))+
    '<div class="line space">'+jump(31,'服务自检','settings-2')+btn('退出登录','atlasBridge.logout()')+'</div>')
}
function openWorkspace(i){
 atlasBridge.navigate(workRoutes[i][1])
}
function workspaceLink(){
 if(!page||page>5||fn===20||fn===21)return ''
 return '<div class="tools live-links">'+tag('重庆实证图集 · 快照 3')+
   btn('当前库 · '+workRoutes[page][0],'openWorkspace('+page+')','database')+'</div>'
}
async function checkServices(){
 const el=$('#services')
 if(!el)return
 try{
   const values=await atlasBridge.health()
   if(el.isConnected)el.innerHTML=table(['服务','状态'],['数据库','本机资料库','后台任务'].map((title,i)=>[title,esc(values[i])]))
 }catch{
   if(el.isConnected)el.textContent='无法获取服务状态，请检查本机服务和登录会话。'
 }
}
function recoveryGuide(){
 return card('备份与恢复',tip('停止服务后，将当前数据库、原件目录和部署配置一同备份，保存到受控目录。使用独立副本进行恢复演练，核对资料版本与运行证据后再切换。')+
   actions(jump(7,'管理快照'),jump(31,'检查服务'),jump(26,'导出图集核验包'))+
   tip('快照切换只改变当前版本。核验包仅含归档结果与证据摘要。完整备份与恢复步骤见仓库 docs/deployment-and-recovery.md。'))
}
