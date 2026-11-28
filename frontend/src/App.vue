<template>
  <div class="app-shell">
    <header class="top-bar glass-panel">
      <h1 class="brand">国土空间数据智能系统</h1>
      <nav>
        <RouterLink to="/">指挥中心</RouterLink>
        <RouterLink to="/map">三维专题地图</RouterLink>
        <RouterLink to="/analysis">数据分析室</RouterLink>
        <RouterLink to="/assistant">AI 工作台</RouterLink>
        <RouterLink to="/data">数据接入中心</RouterLink>
      </nav>
    </header>
    <main class="content">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.app-shell { min-height: 100vh; display: flex; flex-direction: column; }
.top-bar {
  display: flex; align-items: center; gap: 24px;
  margin: 12px; padding: 12px 20px;
}
.brand {
  font-size: 18px; margin: 0;
  color: var(--holo-primary);
  text-shadow: 0 0 12px rgba(0, 229, 255, 0.6);
  letter-spacing: 2px;
}
nav { display: flex; gap: 16px; }
nav a {
  color: var(--holo-text-dim); text-decoration: none; font-size: 14px;
  padding: 4px 10px; border-radius: 6px;
}
nav a.router-link-active {
  color: var(--holo-primary);
  background: rgba(0, 229, 255, 0.08);
  box-shadow: 0 0 8px rgba(0, 229, 255, 0.2);
}
.content { flex: 1; padding: 0 12px 12px; }
</style>
