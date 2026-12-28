let overviewChart,chartObserver,chartMode=0
function clearOverviewChart(){
 chartObserver?.disconnect()
 overviewChart?.dispose()
 chartObserver=overviewChart=null
}
function trendPanel(){
 return `<section class="panel chartStage"><div class="line"><h2>全市年度趋势</h2>${seg(['建成面积','净变化'],chartMode,'switchChart')}</div><div id="yearChart" aria-label="重庆市建成类年度趋势图">${chart(chartMode?changes:all,chartMode?allYears.slice(1):allYears,530,206,year)}</div><div class="line"><small>IO · km²　${chartMode?'相邻两年共同有效范围':'单期有效像元'}</small><small>${chartMode && year===2017?'2017 年无上期数据 · ':''}选取年份查看地图</small></div></section>`
}
function switchChart(i){chartMode=i;render()}
function startOverviewChart(){
 if(!window.echarts||!$('#yearChart'))return
 const el=$('#yearChart'),dark=theme===1,vals=chartMode?changes:all, xs=chartMode?allYears.slice(1):allYears
 const accent=dark?'#63fbe7':theme===2?'#4267e4':'#078477',second=dark?'#9174ff':'#51cda2',label=dark?'#b7c4e0':'#516679'
 el.replaceChildren()
 let ec=overviewChart=echarts.init(el,null,{renderer:'svg'})
 ec.setOption({
  animationDuration:matchMedia('(prefers-reduced-motion: reduce)').matches?0:850,
  grid:{left:9,right:18,top:27,bottom:8,containLabel:true},
  textStyle:{fontFamily:'Arial, Microsoft YaHei, sans-serif'},
  tooltip:{trigger:'axis',confine:true,backgroundColor:'#101b35',borderColor:'#415378',textStyle:{color:'#fff'},formatter:p=>p[0].name+' 年　'+fmt(p[0].value)+' km²'},
  xAxis:{type:'category',data:xs.map(y=>({value:String(y),textStyle:y===year?{color:accent,fontWeight:700}:undefined})),boundaryGap:!!chartMode,axisLine:{show:false},axisTick:{show:false},axisLabel:{color:label,margin:14,fontSize:12,hideOverlap:true}},
  yAxis:{type:'value',scale:!chartMode,splitNumber:4,axisLabel:{color:label,fontSize:12},splitLine:{lineStyle:{color:dark?'#a5bfff24':'#23465a1f',type:'dashed'}}},
  series:chartMode?[{type:'bar',barMaxWidth:34,data:vals.map((value,i)=>({value,itemStyle:{opacity:xs[i]===year||year===2017?1:.6,color:value<0?'#ff826f':accent,borderRadius:5}}))}]:[{type:'line',smooth:.15,showSymbol:true,symbolSize:(_,p)=>xs[p.dataIndex]===year?14:7,symbol:'circle',itemStyle:{color:accent,borderColor:dark?'#091733':'white',borderWidth:2},lineStyle:{color:new echarts.graphic.LinearGradient(0,0,1,0,[{offset:0,color:second},{offset:1,color:accent}]),width:3.5,shadowColor:accent+'55',shadowBlur:9},areaStyle:{color:new echarts.graphic.LinearGradient(0,0,0,1,[{offset:0,color:accent+'90'},{offset:1,color:second+'05'}])},data:vals}]
 })
 ec.getZr().on('click',p=>{
  const px=[p.offsetX,p.offsetY]
  if(!ec.containPixel({gridIndex:0},px))return
  let i=Math.round(ec.convertFromPixel({xAxisIndex:0},p.offsetX))
  if(xs[i])goMap(chartMode?1:0,xs[i])
 })
 chartObserver=new ResizeObserver(()=>{if(overviewChart===ec)ec.resize()})
 chartObserver.observe(el)
}
function credits(){
 const oss=[['ECharts 6.1.0','apache/echarts','echarts','Apache-2.0'],['Fuse.js 7.1.0','krisk/Fuse','fuse','Apache-2.0'],['Bayes 0.0.7','ttezel/bayes','bayes','MIT']]
 popup('影像与开源组件',`<div class="credits"><h3>重庆城市摄影</h3><p><a href="https://commons.wikimedia.org/wiki/File:Chongqing_Skyline_At_Night.png" target="_blank" rel="noopener">Chongqing Skyline At Night</a> · Maple Doctor</p><p><a href="https://commons.wikimedia.org/wiki/File:重庆市渝中区半岛.jpg" target="_blank" rel="noopener">重庆市渝中区半岛</a> · 夏枫水月</p><p>来源为 Wikimedia Commons。网页使用缩放、局部取景和渐变遮罩，两张照片及其适配图均沿用 <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noopener">CC BY-SA 4.0</a>。城市照片仅作界面背景。</p>
 <h3>新增组件</h3>${oss.map(([label,repo,file,lic])=>'<p><a target="_blank" rel="noopener" href="https://github.com/'+repo+'">'+label+'</a>　<a href="/atlas/vendor/'+file+'-LICENSE.txt" target="_blank">'+lic+'</a></p>').join('')}
 <p><a href="/atlas/vendor/echarts-NOTICE.txt" target="_blank">ECharts NOTICE</a> · Bayes 使用浏览器模块封装。对话布局参考 <a href="https://github.com/assistant-ui/assistant-ui" target="_blank" rel="noopener">assistant-ui</a>，问题解析和数据查询为本项目实现。</p>
 <h3>地图与文件</h3><p><a href="/atlas/three-license.txt" target="_blank">Three.js</a> · <a href="/atlas/icons-license.txt" target="_blank">Lucide 图标</a> · <a href="/atlas/zip-license.txt" target="_blank">zip.js</a></p></div>`)
}
function chatRoom(){
 return `<section class="qaGrid">${qaBox()}<div class="qaContext"><section class="contextCard panel"><div class="cityMini"><button class="byline" onclick="credits()">${ic('info',14)} 图片来源</button></div><div class="contextBody"><h3>${ic('map-pin',17)} 当前研究范围</h3>${dSel()}${info('年份',year)}${info(metrics[metric],fmt(value(district()),prec())+' '+unit())}${info('数据版本','快照 3 · #'+activeRun())}${actions(btn('证据追溯','trace()','network'),jump(20,'地图','map'))}</div></section>
 <div class="panel"><h3>对话工具</h3>${jump(29,'大模型对话 · 当前资料库','sparkles')}<a class="btn" href="/admin/yujian/" target="_blank" rel="noopener">管理员模型设置 ↗</a>${jump(28,'查看报告草稿','file-text')}${btn('导出对话','exportQA()','download')}${btn('影像与组件','credits()','book-open')}${tip('查数在浏览器完成。模型解读仅接收全市指标摘要。完整对话请进入当前资料库。')}</div></div></section>`
}
function exportQA(){
 if(!historyQA.length){popup('暂无对话',tip('先发送问题，再导出回答和运行编号。'));return}
 download('山城地研_问答记录.txt',historyQA.map(a=>'问　'+a.q+'\n答　'+a.result+'\n'+a.refs.map(n=>'运行 #'+n).join('、')).join('\n\n'))
}
