<script setup lang="ts">
import { computed } from 'vue'
import type { IncidentEvidence } from '../types'

const props = defineProps<{ evidence: IncidentEvidence[] }>()
const points = computed(() => [...props.evidence].sort((a, b) => a.videoTimeSec - b.videoTimeSec))
const maxTime = computed(() => Math.max(1, points.value.reduce((max, item) => Math.max(max, item.videoTimeSec), 0)))
const x = (time: number) => 4 + time / maxTime.value * 592
const y = (confidence: number) => 152 - confidence * 144
const line = computed(() => points.value.map((item) => `${x(item.videoTimeSec)},${y(item.confidence)}`).join(' '))
</script>

<template>
  <div class="evidence-chart">
    <p v-if="!points.length" class="chart-empty">此快照没有冻结检测帧，可查看缺失数据和原始视频记录。</p>
    <template v-else>
      <div class="chart-plot">
        <div class="chart-y-axis" aria-hidden="true"><span>100%</span><span>50%</span><span>0%</span></div>
        <svg viewBox="0 0 600 160" preserveAspectRatio="none" role="img" aria-label="冻结证据的检测分数时间图，纵轴为0至100%的检测分数，详细数值见下方数据表">
          <title>检测分数随视频时间分布</title>
          <line v-for="value in [0, 0.5, 1]" :key="value" x1="4" x2="596" :y1="y(value)" :y2="y(value)" class="chart-grid" />
          <polyline :points="line" class="chart-line" />
          <circle v-for="item in points" :key="item.id" :cx="x(item.videoTimeSec)" :cy="y(item.confidence)" r="4" class="chart-point"><title>{{ item.videoTimeSec.toFixed(2) }} 秒，检测分数 {{ (item.confidence * 100).toFixed(1) }}%</title></circle>
        </svg>
      </div>
      <div class="chart-x-axis" aria-hidden="true"><span>0 秒</span><span>{{ maxTime.toFixed(1) }} 秒</span></div>
      <p class="chart-axis-caption">视频时间 · 检测分数不是火灾概率</p>
      <details class="chart-table"><summary>查看证据数据表（{{ points.length }} 帧）</summary><div class="table-scroll"><table><caption class="sr-only">冻结检测证据：视频时间、检测分数与回看链接</caption><thead><tr><th scope="col">视频时间</th><th scope="col">检测分数</th><th scope="col">证据 ID</th><th scope="col">操作</th></tr></thead><tbody><tr v-for="item in points" :key="item.id"><td>{{ item.videoTimeSec.toFixed(2) }} 秒</td><td>{{ (item.confidence * 100).toFixed(1) }}%</td><td>{{ item.id }}</td><td><a :href="item.videoEvidenceUrl" target="_blank" rel="noopener">回看证据</a></td></tr></tbody></table></div></details>
    </template>
  </div>
</template>
