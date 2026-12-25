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
// Keyboard shortcuts, navigation and themes are owned by WorkspaceFrame.
function atlasEscape(event) {
 if (event.key==='Escape' && !$('#modal')?.open && expanded) {
   expanded=false
   render()
 }
}
