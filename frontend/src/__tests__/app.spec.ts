import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createRouter, createMemoryHistory } from 'vue-router'
import App from '../App.vue'

describe('App shell', () => {
  it('renders five nav links', async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/', component: { template: '<div />' } }],
    })
    const wrapper = mount(App, { global: { plugins: [createPinia(), router] } })
    await router.isReady()
    expect(wrapper.text()).toContain('指挥中心')
    expect(wrapper.text()).toContain('三维专题地图')
    expect(wrapper.text()).toContain('数据分析室')
    expect(wrapper.text()).toContain('AI 工作台')
    expect(wrapper.text()).toContain('数据接入中心')
  })
})
