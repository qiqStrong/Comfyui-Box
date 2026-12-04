/**
 * CreatorRecommendationGrid 组件使用示例
 */

import { CreatorRecommendationGrid } from './CreatorRecommendationGrid'

/**
 * 基本使用示例
 */
export const BasicExample = () => {
  return (
    <div className="min-h-screen bg-gray-50 p-8 dark:bg-dark-background">
      <div className="mx-auto max-w-6xl">
        <h1 className="mb-6 text-2xl font-bold text-gray-900 dark:text-dark-text-primary">
          CreatorRecommendationGrid 组件示例
        </h1>
        
        {/* 基本使用 */}
        <section className="mb-8">
          <h2 className="mb-4 text-xl font-semibold text-gray-800 dark:text-dark-text-primary">
            基本使用
          </h2>
          <CreatorRecommendationGrid />
        </section>

        {/* 自定义样式 */}
        <section className="mb-8">
          <h2 className="mb-4 text-xl font-semibold text-gray-800 dark:text-dark-text-primary">
            自定义样式
          </h2>
          <CreatorRecommendationGrid className="shadow-lg" />
        </section>

        {/* 在容器中使用 */}
        <section className="mb-8">
          <h2 className="mb-4 text-xl font-semibold text-gray-800 dark:text-dark-text-primary">
            在容器中使用
          </h2>
          <div className="mx-auto max-w-4xl">
            <CreatorRecommendationGrid />
          </div>
        </section>
      </div>
    </div>
  )
}

/**
 * 响应式布局示例
 */
export const ResponsiveExample = () => {
  return (
    <div className="min-h-screen bg-gray-50 p-8 dark:bg-dark-background">
      <div className="space-y-8">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-dark-text-primary">
          响应式布局示例
        </h1>
        
        {/* 超小屏模拟 (< 640px) */}
        <section>
          <h2 className="mb-4 text-xl font-semibold text-gray-800 dark:text-dark-text-primary">
            超小屏 (&lt; 640px) - 1列布局
          </h2>
          <div className="max-w-sm">
            <CreatorRecommendationGrid />
          </div>
        </section>

        {/* 小屏模拟 (640px - 1023px) */}
        <section>
          <h2 className="mb-4 text-xl font-semibold text-gray-800 dark:text-dark-text-primary">
            小屏 (640px - 1023px) - 2列布局
          </h2>
          <div className="max-w-2xl">
            <CreatorRecommendationGrid />
          </div>
        </section>

        {/* 大屏 (>= 1024px) */}
        <section>
          <h2 className="mb-4 text-xl font-semibold text-gray-800 dark:text-dark-text-primary">
            大屏 (&gt;= 1024px) - 3列布局
          </h2>
          <div className="max-w-6xl">
            <CreatorRecommendationGrid />
          </div>
        </section>
      </div>
    </div>
  )
}

/**
 * 深色主题示例
 */
export const DarkThemeExample = () => {
  return (
    <div className="dark">
      <div className="min-h-screen bg-dark-background p-8">
        <div className="mx-auto max-w-6xl">
          <h1 className="mb-6 text-2xl font-bold text-dark-text-primary">
            深色主题示例
          </h1>
          
          <CreatorRecommendationGrid />
        </div>
      </div>
    </div>
  )
}

/**
 * 完整页面集成示例
 */
export const FullPageExample = () => {
  return (
    <div className="min-h-screen bg-gray-50 dark:bg-dark-background">
      {/* 页面头部 */}
      <header className="bg-white shadow-sm dark:bg-dark-secondary">
        <div className="mx-auto max-w-7xl px-4 py-6">
          <h1 className="text-3xl font-bold text-gray-900 dark:text-dark-text-primary">
            ComfyUI 启动器
          </h1>
        </div>
      </header>

      {/* 主要内容 */}
      <main className="mx-auto max-w-7xl px-4 py-8">
        <div className="space-y-8">
          {/* 其他内容区域 */}
          <section className="rounded-lg bg-white p-6 shadow dark:bg-dark-secondary">
            <h2 className="mb-4 text-xl font-semibold text-gray-900 dark:text-dark-text-primary">
              系统状态
            </h2>
            <p className="text-gray-600 dark:text-dark-text-secondary">
              ComfyUI 运行正常
            </p>
          </section>

          {/* 创作者推荐区域 */}
          <CreatorRecommendationGrid />

          {/* 其他内容区域 */}
          <section className="rounded-lg bg-white p-6 shadow dark:bg-dark-secondary">
            <h2 className="mb-4 text-xl font-semibold text-gray-900 dark:text-dark-text-primary">
              快速操作
            </h2>
            <p className="text-gray-600 dark:text-dark-text-secondary">
              启动 ComfyUI、打开工作流等
            </p>
          </section>
        </div>
      </main>
    </div>
  )
}

export default BasicExample
