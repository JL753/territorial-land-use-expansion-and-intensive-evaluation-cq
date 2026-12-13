import { mount } from '@vue/test-utils'
import DataSources from '../components/library/DataSources.vue'

it('filters source platforms by keyword and category and can restore the full directory', async () => {
  const view = mount(DataSources)
  try {
    expect(view.findAll('.source-card')).toHaveLength(8)
    await view.get('input[type="search"]').setValue('土地覆盖')
    expect(view.findAll('.source-card')).toHaveLength(1)
    expect(view.text()).toContain('时空数据云')
    await view.get('input[type="search"]').setValue('not-a-source')
    expect(view.text()).toContain('没有匹配的数据平台')
    await view.get('button').trigger('click')
    expect(view.findAll('.source-card')).toHaveLength(5)
    await view.get('select').setValue('高程与地形')
    expect(view.findAll('.source-card')).toHaveLength(3)
    expect(view.text()).toContain('Copernicus Data Space')
    await view.get('select').setValue('地图与地理服务')
    expect(view.findAll('.source-card')).toHaveLength(1)
    expect(view.text()).toContain('天地图目录')
  } finally { view.unmount() }
})
