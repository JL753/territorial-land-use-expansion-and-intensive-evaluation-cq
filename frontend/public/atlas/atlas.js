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
 return `<header>${btn('导航',"document.body.classList.toggle('menu')",'menu','mobile')}<div class="crumb"><span>${theme?'山城地研':'重庆市'}</span>${ic('chevron-right',14)}<strong>${titles[page]}</strong></div><div class="gap"></div><div class="seg themes">${chooseStyle}</div><div class="gap"></div><button class="searchBox" onclick="search()" aria-label="定位区县" title="搜索区县 (Ctrl + K)">${ic('search',17)}<span>搜索区县和功能</span><kbd>Ctrl K</kbd></button>${btn('预览说明','about()','circle-help','icon')}</header>`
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
document.addEventListener('keydown',e=>{
 if(e.key.toLowerCase()==='k'&&(e.ctrlKey||e.metaKey)&&!$('#modal').open){
  e.preventDefault();search()
 }
 if(e.key==='Escape'&&!$('#modal').open){
  document.body.classList.remove('menu')
  if(expanded){expanded=false;render()}
 }
})
