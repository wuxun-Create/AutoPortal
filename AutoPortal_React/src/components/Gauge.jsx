import {useEffect, useRef, useState} from 'react';
import {Section} from '@astryxdesign/core/Section';

/**
 * 5) SVG 表盘：stroke-dashoffset 走弧 + 指针弹簧转动 + 数字随帧滚动
 * 10) 状态脉冲：执行中时表盘外圈做扩散脉冲
 *
 * 颜色全部走主题 token（--color-accent / --color-border / --color-text-*），不写死。
 */

const RADIUS = 78;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;
const SWEEP = 0.75; // 270°
const START = 135; // 起始角度（左下）

const MODE_COLOR = {
  idle: 'var(--color-text-secondary)',
  run: 'var(--color-accent)',
  ok: 'var(--color-text-success, var(--color-accent))',
  fail: 'var(--color-text-error, var(--color-accent))',
};

export function Gauge({value = 0, mode = 'idle', caption}) {
  const target = Math.max(0, Math.min(100, Number(value) || 0));
  const [shown, setShown] = useState(target);
  const frameRef = useRef(0);

  // 数字随帧滚动：接近时减速，读起来像机械表
  useEffect(() => {
    const from = shown;
    const delta = target - from;
    if (Math.abs(delta) < 0.4) {
      setShown(target);
      return undefined;
    }
    const started = performance.now();
    const tick = (now) => {
      const t = Math.min(1, (now - started) / 620);
      const eased = 1 - Math.pow(1 - t, 3);
      setShown(from + delta * eased);
      if (t < 1) frameRef.current = requestAnimationFrame(tick);
    };
    frameRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frameRef.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target]);

  const arcLength = CIRCUMFERENCE * SWEEP;
  const filled = (arcLength * Math.min(100, Math.max(0, shown))) / 100;
  const needleAngle = START + SWEEP * 360 * (Math.min(100, Math.max(0, shown)) / 100) + 90;
  const color = MODE_COLOR[mode] || MODE_COLOR.idle;

  return (
    <Section variant="transparent" padding={0} label="连接进度">
      <svg viewBox="0 0 200 150" width="190" height="140" role="img" aria-label={`连接进度 ${Math.round(shown)}%`}>
        {/* 轨道 */}
        <circle
          cx="100"
          cy="100"
          r={RADIUS}
          fill="none"
          stroke="var(--color-border)"
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={`${arcLength} ${CIRCUMFERENCE}`}
          transform="rotate(135 100 100)"
          opacity="0.55"
        />
        {/* 进度弧 */}
        <circle
          className="ap-gauge-arc"
          cx="100"
          cy="100"
          r={RADIUS}
          fill="none"
          stroke={color}
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={`${arcLength} ${CIRCUMFERENCE}`}
          strokeDashoffset={arcLength - filled}
          transform="rotate(135 100 100)"
        />
        {/* 指针 */}
        <g className="ap-gauge-needle" style={{transform: `rotate(${needleAngle}deg)`, transformOrigin: '100px 100px'}}>
          <line x1="100" y1="100" x2="100" y2="36" stroke={color} strokeWidth="3" strokeLinecap="round" />
          <circle cx="100" cy="100" r="5" fill={color} />
        </g>
        {/* 执行中：外圈脉冲 */}
        {/* 数字随帧滚动（画在表盘中心，位置精确） */}
        <text
          x="100"
          y="96"
          textAnchor="middle"
          fill="var(--color-text-primary)"
          fontSize="34"
          fontWeight="700"
          style={{fontVariantNumeric: 'tabular-nums'}}
        >
          {Math.round(shown)}
        </text>
        <text x="100" y="118" textAnchor="middle" fill="var(--color-text-secondary)" fontSize="12">
          {caption || '进度'}
        </text>
        {mode === 'run' ? (
          <circle className="ap-pulse" cx="100" cy="100" r={RADIUS + 10} fill="none" stroke={color} strokeWidth="2" opacity="0.5" />
        ) : null}
      </svg>

    </Section>
  );
}