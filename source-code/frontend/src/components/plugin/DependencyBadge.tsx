/**
 * 依赖更新徽章组件
 * 
 * 显示闪烁的悬浮叹号,提示用户依赖有更新
 */

import React, { useState } from 'react';
import { AlertCircle } from 'lucide-react';

interface DependencyBadgeProps {
  show: boolean;
}

export const DependencyBadge: React.FC<DependencyBadgeProps> = ({ show }) => {
  const [isHovered, setIsHovered] = useState(false);

  if (!show) return null;

  return (
    <>
      {/* 提示图标 - 绝对定位在右下角 */}
      <div 
        className="absolute -bottom-1 -right-1 z-10"
        onMouseEnter={() => setIsHovered(true)}
        onMouseLeave={() => setIsHovered(false)}
      >
        <div className="relative">
          <AlertCircle className="size-3.5 animate-pulse text-orange-500" />
          <span className="absolute inset-0 animate-ping">
            <AlertCircle className="size-3.5 text-orange-500 opacity-75" />
          </span>
        </div>
      </div>
      
      {/* 悬浮提示 */}
      {isHovered && (
        <div className="absolute -bottom-8 left-1/2 z-50 -translate-x-1/2 whitespace-nowrap rounded bg-gray-900 px-2 py-1 text-xs text-white shadow-lg">
          依赖有更新
          <div className="absolute -top-0.5 left-1/2 size-1.5 -translate-x-1/2 rotate-45 bg-gray-900" />
        </div>
      )}
    </>
  );
};

export default DependencyBadge;
