<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { errorMessage } from '../api/http'
import { safeReturnPath } from '../router'
import { useSessionStore } from '../stores/session'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const username = ref('')
const password = ref('')
const busy = ref(false)
const problem = ref('')

async function signIn() {
  if (busy.value || !username.value.trim() || !password.value) return
  busy.value = true
  problem.value = ''
  try {
    await session.login(username.value.trim(), password.value)
    await router.replace(safeReturnPath(route.query.next, router))
  } catch (error) {
    problem.value = errorMessage(error)
  } finally {
    password.value = ''
    busy.value = false
  }
}
</script>

<template>
  <div class="access">
    <section class="survey" aria-labelledby="system-title">
      <p class="eyebrow">山城地研 <span aria-hidden="true">/</span> GIS RESEARCH</p>
      <h1 id="system-title">国土空间<br><em>数据研究平台</em></h1>
      <p class="lead">建设用地扩张与集约利用评价</p>
      <div class="survey-grid" aria-hidden="true"><i></i><i></i><i></i></div>
      <ol class="research-path" aria-label="研究流程">
        <li><span>01</span> 增量归档</li>
        <li><span>02</span> 口径核对</li>
        <li><span>03</span> 固定快照复算</li>
      </ol>
    </section>
    <section class="access-form" aria-labelledby="access-title">
      <p class="eyebrow"><span class="light" aria-hidden="true"></span> LOCAL WORKSPACE</p>
      <h2 id="access-title">登录研究工作区</h2>
      <p class="instruction">使用管理员创建的本地账号。登录后可访问本项目的资料与分析结果。</p>
      <form @submit.prevent="signIn">
        <label for="account">用户名</label>
        <input id="account" v-model="username" autocomplete="username" maxlength="150" required :disabled="busy" />
        <label for="password">密码</label>
        <input id="password" v-model="password" type="password" autocomplete="current-password" maxlength="1024" required :disabled="busy" />
        <p v-if="problem || session.problem" class="message" role="alert">{{ problem || session.problem }}</p>
        <button type="submit" :disabled="busy">{{ busy ? '正在验证会话…' : '进入工作区' }} <span aria-hidden="true">↗</span></button>
      </form>
    </section>
  </div>
</template>

<style scoped>
.access {
  display: grid; grid-template-columns: minmax(0, 1.24fr) minmax(0, 1fr); align-items: center;
  gap: clamp(2.5rem, 8vw, 8rem); max-width: 69rem; min-height: calc(100svh - 4rem);
  margin: auto; padding: 2rem clamp(1.25rem, 6vw, 4rem); box-sizing: border-box;
}
.survey { position: relative; align-self: center; isolation: isolate; padding-block: 2rem; }
.eyebrow { color: var(--text-muted); font: 600 .73rem/1.6 var(--font-mono); letter-spacing: .17em; margin: 0 0 1.3rem; }
.eyebrow span:not(.light) { margin-inline: .6rem; color: var(--holo-primary); }
h1 { margin: 0; font-family: var(--font-display); color: var(--text-heading); font-size: clamp(2.4rem, 5.3vw, 4.75rem); line-height: 1.14; letter-spacing: -.06em; }
h1 em { color: var(--text-brand); font-style: normal; }
.lead { margin-block: 1.5rem 2.8rem; font-size: 1.05rem; color: var(--text-muted); }
.survey-grid {
  position: absolute; inset: 16% 0 0 0; z-index: -1; pointer-events: none;
  background-image: linear-gradient(var(--line) 1px, transparent 1px), linear-gradient(90deg, var(--line) 1px, transparent 1px);
  background-size: 30px 30px; mask-image: linear-gradient(135deg, transparent 8%, black 44%, transparent 88%);
  transform: perspective(460px) rotateX(48deg) rotateZ(-5deg);
}
.survey-grid i { position: absolute; border: 1px solid var(--line-strong); inset: 29% 21%; }
.survey-grid i:nth-child(2) { inset: 37% 12%; }
.survey-grid i:nth-child(3) { inset: 18% 36%; }
.research-path { list-style: none; margin: 0; padding: .9rem 0; display: flex; flex-wrap: wrap; gap: .9rem 1.2rem; border-top: 1px solid var(--line); color: var(--text-body); font-size: .81rem; }
.research-path span { color: var(--text-brand); font: .74rem var(--font-mono); margin-right: .35rem; }
.access-form { border: 1px solid var(--line); border-top: 2px solid var(--brand-500); border-radius: var(--radius-lg); background: var(--surface-card); padding: clamp(1.4rem, 3.4vw, 2.6rem); box-shadow: var(--shadow-card); }
.light { display: inline-block; width: .45rem; height: .45rem; background: var(--brand-500); margin-right: .55rem; transform: rotate(45deg); }
h2 { font-size: 1.48rem; margin: .4rem 0 .6rem; }
.instruction { margin: 0 0 1.5rem; line-height: 1.75; color: var(--text-muted); font-size: .9rem; }
form { display: grid; gap: .55rem; }
label { font-size: .87rem; font-weight: 600; }
input { padding: .75rem; color: var(--text-body); border: 1px solid var(--line-strong); border-radius: var(--radius-sm); background: var(--surface-field); font: inherit; min-width: 0; margin-bottom: .65rem; }
button { display: flex; justify-content: space-between; padding: .74rem .92rem; border: 0; border-radius: var(--radius-sm); background: var(--brand-500); color: var(--text-on-brand); font: inherit; font-weight: 700; cursor: pointer; }
button:disabled { opacity: .55; cursor: progress; }
button:focus-visible, input:focus-visible { outline: 2px solid var(--focus-ring); outline-offset: 3px; }
.message { color: var(--warning); line-height: 1.5; margin: .3rem 0; font-size: .88rem; }
@media (max-width: 730px) { .access { grid-template-columns: 1fr; gap: .7rem; min-height: 0; } .survey { padding-block: .6rem; } .lead { margin-bottom: 1.4rem; } }
</style>

<style scoped>
.access{position:relative;isolation:isolate}
.access:before{content:'';position:fixed;inset:0;z-index:-1;background:radial-gradient(ellipse at 75% 15%,#6459dc39,transparent 53%),radial-gradient(ellipse at 15% 74%,#00d6c02e,transparent 48%)}
.survey{padding:clamp(1.2rem,3vw,2.9rem);border-radius:24px;overflow:hidden;background:linear-gradient(134deg,#0b1838,#075451);color:white;box-shadow:0 14px 60px #03274826}
.survey h1{color:#fff}.survey h1 em,.survey .eyebrow,.survey .research-path span{color:#a3fce8}
.survey .lead,.survey li,.survey .research-path{color:#f5ffff}
.survey-grid{opacity:.5;mask-image:none;inset:35% -10% -40%;background-image:linear-gradient(#65efea4a 1px,transparent 1px),linear-gradient(90deg,#93ebf24a 1px,transparent 1px)}
.survey-grid i{border-color:#78ffeab0}
@media(max-width:730px){.access{padding:1.2rem}.research-path{display:none}.survey .lead{margin:.8rem 0}.survey h1{font-size:2rem}}
</style>
