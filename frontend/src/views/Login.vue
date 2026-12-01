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
      <p class="eyebrow">LAND OBSERVATORY <span aria-hidden="true">/</span> 县域研究</p>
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
.eyebrow { color: #91b9c9; font: 600 .73rem/1.6 Consolas, monospace; letter-spacing: .17em; margin: 0 0 1.3rem; }
.eyebrow span:not(.light) { margin-inline: .6rem; color: var(--holo-primary); }
h1 { margin: 0; font-size: clamp(2.4rem, 5.3vw, 4.75rem); line-height: 1.14; letter-spacing: -.06em; }
h1 em { color: #89ecf6; font-style: normal; }
.lead { margin-block: 1.5rem 2.8rem; font-size: 1.05rem; color: #adc3d7; }
.survey-grid {
  position: absolute; inset: 16% -6% -5% -9%; z-index: -1; pointer-events: none;
  background-image: linear-gradient(#38536533 1px, transparent 1px), linear-gradient(90deg, #38536533 1px, transparent 1px);
  background-size: 30px 30px; mask-image: linear-gradient(135deg, transparent 8%, black 44%, transparent 88%);
  transform: perspective(460px) rotateX(48deg) rotateZ(-11deg) translateY(12%);
}
.survey-grid i { position: absolute; border: 1px solid #4ee1f369; inset: 29% 21%; }
.survey-grid i:nth-child(2) { inset: 37% 12%; }
.survey-grid i:nth-child(3) { inset: 18% 36%; }
.research-path { list-style: none; margin: 0; padding: .9rem 0; display: flex; flex-wrap: wrap; gap: .9rem 1.2rem; border-top: 1px solid #264358; color: #c2d6e4; font-size: .81rem; }
.research-path span { color: #73dce9; font: .74rem Consolas, monospace; margin-right: .35rem; }
.access-form { border: 1px solid #294657; border-top: 2px solid #67d9e4; background: #0c1929; padding: clamp(1.4rem, 3.4vw, 2.6rem); box-shadow: 0 20px 70px #0006; }
.light { display: inline-block; width: .45rem; height: .45rem; background: #80ebf3; margin-right: .55rem; transform: rotate(45deg); }
h2 { font-size: 1.48rem; margin: .4rem 0 .6rem; }
.instruction { margin: 0 0 1.5rem; line-height: 1.75; color: #b4c6d8; font-size: .9rem; }
form { display: grid; gap: .55rem; }
label { font-size: .87rem; font-weight: 600; }
input { padding: .75rem; color: #e7f6ff; border: 1px solid #3b5369; border-radius: 4px; background: #060e19; font: inherit; min-width: 0; margin-bottom: .65rem; }
button { display: flex; justify-content: space-between; padding: .74rem .92rem; border: 0; border-radius: 3px; background: #7be8f1; color: #091522; font: inherit; font-weight: 700; cursor: pointer; }
button:disabled { opacity: .55; cursor: progress; }
button:focus-visible, input:focus-visible { outline: 2px solid #defffb; outline-offset: 3px; }
.message { color: #ffcc81; line-height: 1.5; margin: .3rem 0; font-size: .88rem; }
@media (max-width: 730px) { .access { grid-template-columns: 1fr; gap: .7rem; min-height: 0; } .survey { padding-block: .6rem; } .lead { margin-bottom: 1.4rem; } }
</style>
