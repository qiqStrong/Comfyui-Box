/**
 * GitErrorPopover 组件 - 单元测试
 * 
 * 测试 GitErrorPopover 组件的各种功能：
 * - 新错误类型的图标颜色
 * - causes 和 solutions 的解析和显示
 * - 向后兼容性（无 causes/solutions 时的回退）
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { GitErrorPopover } from './GitErrorPopover';
import type { ErrorType } from './GitErrorPopover';

// Mock useToast hook
vi.mock('@/hooks/useToast', () => ({
  useToast: () => ({
    success: vi.fn(),
    error: vi.fn(),
    info: vi.fn(),
    warning: vi.fn(),
  }),
}));

describe('GitErrorPopover', () => {
  const defaultProps = {
    errorType: 'unknown' as ErrorType,
    errorMessage: '测试错误消息',
    errorDetail: '详细的错误日志信息',
    pluginName: '测试插件',
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe('基本渲染', () => {
    it('应该正确渲染错误消息按钮', () => {
      render(<GitErrorPopover {...defaultProps} />);
      expect(screen.getByText('测试错误消息')).toBeInTheDocument();
    });

    it('应该在点击按钮后显示对话框', async () => {
      render(<GitErrorPopover {...defaultProps} />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('Git 信息获取失败')).toBeInTheDocument();
        expect(screen.getByText(/测试插件/)).toBeInTheDocument();
      });
    });

    it('应该通过关闭按钮关闭对话框', async () => {
      render(<GitErrorPopover {...defaultProps} />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('Git 信息获取失败')).toBeInTheDocument();
      });
      
      const closeButton = screen.getByRole('button', { name: /close/i });
      fireEvent.click(closeButton);
      
      await waitFor(() => {
        expect(screen.queryByText('Git 信息获取失败')).not.toBeInTheDocument();
      });
    });
  });

  describe('错误类型图标颜色', () => {
    it('remote 类型应该显示 info 颜色', () => {
      const { container } = render(
        <GitErrorPopover {...defaultProps} errorType="remote" />
      );
      const button = container.querySelector('button');
      expect(button?.className).toContain('text-info');
    });

    it('branch 类型应该显示 primary 颜色', () => {
      const { container } = render(
        <GitErrorPopover {...defaultProps} errorType="branch" />
      );
      const button = container.querySelector('button');
      expect(button?.className).toContain('text-primary');
    });

    it('commit 类型应该显示 success 颜色', () => {
      const { container } = render(
        <GitErrorPopover {...defaultProps} errorType="commit" />
      );
      const button = container.querySelector('button');
      expect(button?.className).toContain('text-success');
    });

    it('authentication 类型应该显示 warning 颜色', () => {
      const { container } = render(
        <GitErrorPopover {...defaultProps} errorType="authentication" />
      );
      const button = container.querySelector('button');
      expect(button?.className).toContain('text-warning');
    });

    it('conflict 类型应该显示 warning 颜色', () => {
      const { container } = render(
        <GitErrorPopover {...defaultProps} errorType="conflict" />
      );
      const button = container.querySelector('button');
      expect(button?.className).toContain('text-warning');
    });

    it('timeout 类型应该显示 warning 颜色', () => {
      const { container } = render(
        <GitErrorPopover {...defaultProps} errorType="timeout" />
      );
      const button = container.querySelector('button');
      expect(button?.className).toContain('text-warning');
    });

    it('permission 类型应该显示 danger 颜色', () => {
      const { container } = render(
        <GitErrorPopover {...defaultProps} errorType="permission" />
      );
      const button = container.querySelector('button');
      expect(button?.className).toContain('text-danger');
    });

    it('network 类型应该显示 warning 颜色', () => {
      const { container } = render(
        <GitErrorPopover {...defaultProps} errorType="network" />
      );
      const button = container.querySelector('button');
      expect(button?.className).toContain('text-warning');
    });

    it('repository 类型应该显示 muted-foreground 颜色', () => {
      const { container } = render(
        <GitErrorPopover {...defaultProps} errorType="repository" />
      );
      const button = container.querySelector('button');
      expect(button?.className).toContain('text-muted-foreground');
    });

    it('unknown 类型应该显示 muted-foreground 颜色', () => {
      const { container } = render(
        <GitErrorPopover {...defaultProps} errorType="unknown" />
      );
      const button = container.querySelector('button');
      expect(button?.className).toContain('text-muted-foreground');
    });
  });

  describe('后端提供的 causes 和 solutions', () => {
    it('应该优先显示后端提供的 causes 和 solutions', async () => {
      const causes = ['原因1', '原因2', '原因3'];
      const solutions = ['解决方案1', '解决方案2', '解决方案3', '解决方案4'];
      
      render(
        <GitErrorPopover
          {...defaultProps}
          errorType="remote"
          causes={causes}
          solutions={solutions}
        />
      );
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('可能的原因:')).toBeInTheDocument();
        expect(screen.getByText('原因1')).toBeInTheDocument();
        expect(screen.getByText('原因2')).toBeInTheDocument();
        expect(screen.getByText('原因3')).toBeInTheDocument();
        
        expect(screen.getByText('建议操作:')).toBeInTheDocument();
        expect(screen.getByText('解决方案1')).toBeInTheDocument();
        expect(screen.getByText('解决方案2')).toBeInTheDocument();
        expect(screen.getByText('解决方案3')).toBeInTheDocument();
        expect(screen.getByText('解决方案4')).toBeInTheDocument();
      });
    });

    it('应该正确渲染包含中文的 causes 和 solutions', async () => {
      const causes = ['仓库没有配置 origin 远端', '远端配置损坏'];
      const solutions = ['检查是否为有效的 Git 仓库', '运行 git remote add origin <url> 添加远端'];
      
      render(
        <GitErrorPopover
          {...defaultProps}
          errorType="remote"
          causes={causes}
          solutions={solutions}
        />
      );
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('仓库没有配置 origin 远端')).toBeInTheDocument();
        expect(screen.getByText('远端配置损坏')).toBeInTheDocument();
        expect(screen.getByText('检查是否为有效的 Git 仓库')).toBeInTheDocument();
        expect(screen.getByText('运行 git remote add origin <url> 添加远端')).toBeInTheDocument();
      });
    });
  });

  describe('向后兼容性 - 硬编码的解决方案', () => {
    it('当没有提供 causes 和 solutions 时，timeout 类型应该显示默认解决方案', async () => {
      render(<GitErrorPopover {...defaultProps} errorType="timeout" />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('网络连接不稳定')).toBeInTheDocument();
        expect(screen.getByText('远程仓库响应缓慢')).toBeInTheDocument();
        expect(screen.getByText('检查网络连接')).toBeInTheDocument();
      });
    });

    it('当没有提供 causes 和 solutions 时，permission 类型应该显示默认解决方案', async () => {
      render(<GitErrorPopover {...defaultProps} errorType="permission" />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('Git 仓库损坏或不完整')).toBeInTheDocument();
        expect(screen.getByText('文件夹权限不足')).toBeInTheDocument();
      });
    });

    it('当没有提供 causes 和 solutions 时，network 类型应该显示默认解决方案', async () => {
      render(<GitErrorPopover {...defaultProps} errorType="network" />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('无法连接到远程仓库')).toBeInTheDocument();
        expect(screen.getByText('DNS 解析失败')).toBeInTheDocument();
        expect(screen.getByText('SSL 证书问题')).toBeInTheDocument();
      });
    });

    it('当没有提供 causes 和 solutions 时，repository 类型应该显示默认解决方案', async () => {
      render(<GitErrorPopover {...defaultProps} errorType="repository" />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('Git 仓库损坏或不完整')).toBeInTheDocument();
        expect(screen.getByText('仓库没有任何提交记录（空仓库）')).toBeInTheDocument();
      });
    });

    it('当没有提供 causes 和 solutions 时，remote 类型应该显示默认解决方案', async () => {
      render(<GitErrorPopover {...defaultProps} errorType="remote" />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('仓库没有配置远端地址')).toBeInTheDocument();
        expect(screen.getByText('远端配置损坏')).toBeInTheDocument();
      });
    });

    it('当没有提供 causes 和 solutions 时，branch 类型应该显示默认解决方案', async () => {
      render(<GitErrorPopover {...defaultProps} errorType="branch" />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('指定的分支不存在')).toBeInTheDocument();
        expect(screen.getByText('未配置上游分支')).toBeInTheDocument();
      });
    });

    it('当没有提供 causes 和 solutions 时，commit 类型应该显示默认解决方案', async () => {
      render(<GitErrorPopover {...defaultProps} errorType="commit" />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('仓库没有任何提交记录')).toBeInTheDocument();
        expect(screen.getByText('提交对象损坏')).toBeInTheDocument();
      });
    });

    it('当没有提供 causes 和 solutions 时，authentication 类型应该显示默认解决方案', async () => {
      render(<GitErrorPopover {...defaultProps} errorType="authentication" />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('用户名或密码错误')).toBeInTheDocument();
        expect(screen.getByText('访问令牌过期')).toBeInTheDocument();
      });
    });

    it('当没有提供 causes 和 solutions 时，conflict 类型应该显示默认解决方案', async () => {
      render(<GitErrorPopover {...defaultProps} errorType="conflict" />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('本地和远程有冲突的更改')).toBeInTheDocument();
        expect(screen.getByText('存在未暂存的更改')).toBeInTheDocument();
      });
    });

    it('当没有提供 causes 和 solutions 时，unknown 类型应该显示默认解决方案', async () => {
      render(<GitErrorPopover {...defaultProps} errorType="unknown" />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('查看下方的详细日志')).toBeInTheDocument();
        expect(screen.getByText('尝试重新获取')).toBeInTheDocument();
      });
    });
  });

  describe('详细日志功能', () => {
    it('应该能够展开和折叠详细日志', async () => {
      render(<GitErrorPopover {...defaultProps} />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('详细日志')).toBeInTheDocument();
      });
      
      expect(screen.queryByText('详细的错误日志信息')).not.toBeInTheDocument();
      
      const detailButton = screen.getByText('详细日志');
      fireEvent.click(detailButton);
      
      await waitFor(() => {
        expect(screen.getByText('详细的错误日志信息')).toBeInTheDocument();
      });
      
      fireEvent.click(detailButton);
      
      await waitFor(() => {
        expect(screen.queryByText('详细的错误日志信息')).not.toBeInTheDocument();
      });
    });
  });

  describe('重试功能', () => {
    it('当提供 onRetry 回调时应该显示重试按钮', async () => {
      const onRetry = vi.fn();
      render(<GitErrorPopover {...defaultProps} onRetry={onRetry} />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('重试')).toBeInTheDocument();
      });
    });

    it('点击重试按钮应该调用 onRetry 回调并关闭对话框', async () => {
      const onRetry = vi.fn();
      render(<GitErrorPopover {...defaultProps} onRetry={onRetry} />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('重试')).toBeInTheDocument();
      });
      
      const retryButton = screen.getByText('重试');
      fireEvent.click(retryButton);
      
      await waitFor(() => {
        expect(onRetry).toHaveBeenCalledTimes(1);
        expect(screen.queryByText('Git 信息获取失败')).not.toBeInTheDocument();
      });
    });

    it('当没有提供 onRetry 回调时不应该显示重试按钮', async () => {
      render(<GitErrorPopover {...defaultProps} />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('Git 信息获取失败')).toBeInTheDocument();
      });
      
      expect(screen.queryByText('重试')).not.toBeInTheDocument();
    });
  });

  describe('复制日志功能', () => {
    it('应该显示复制日志按钮', async () => {
      render(<GitErrorPopover {...defaultProps} />);
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('复制日志')).toBeInTheDocument();
      });
    });
  });

  describe('边界情况', () => {
    it('应该处理空的 causes 数组', async () => {
      render(
        <GitErrorPopover
          {...defaultProps}
          errorType="remote"
          causes={[]}
          solutions={['解决方案1']}
        />
      );
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('仓库没有配置远端地址')).toBeInTheDocument();
      });
    });

    it('应该处理空的 solutions 数组', async () => {
      render(
        <GitErrorPopover
          {...defaultProps}
          errorType="remote"
          causes={['原因1']}
          solutions={[]}
        />
      );
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('仓库没有配置远端地址')).toBeInTheDocument();
      });
    });

    it('应该处理 undefined 的 causes 和 solutions', async () => {
      render(
        <GitErrorPopover
          {...defaultProps}
          errorType="remote"
          causes={undefined}
          solutions={undefined}
        />
      );
      
      const button = screen.getByText('测试错误消息');
      fireEvent.click(button);
      
      await waitFor(() => {
        expect(screen.getByText('仓库没有配置远端地址')).toBeInTheDocument();
      });
    });
  });
});
