let relief=true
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

function atlasEscape(event) {
 if(!atlasRoot || $('#modal').open)return
 if(event.key==='Escape'&&expanded){expanded=false;render()}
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
