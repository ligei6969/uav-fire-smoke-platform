<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref } from 'vue'
import { api, ApiError } from './api'
import EvidenceChart from './components/EvidenceChart.vue'
import type { AgentRun, FalsePositiveReason, Incident, IncidentSummary, ReviewState, ReviewStatus, Video, VideoAnalysis } from './types'
import './style.css'

type Tab = 'videos' | 'incidents'
const tab = ref<Tab>('videos')
const preview = new URLSearchParams(window.location.search).get('preview') === '1'
const labels: Record<string, string> = {
  NOT_STARTED: '尚未分析', PENDING: '等待分析', SUBMITTED: '已提交', RUNNING: '分析中', PROCESSING: '分析中',
  COMPLETED: '分析完成', PARTIAL_COMPLETED: '部分完成', FAILED: '分析失败', READY: '数据完整',
  INCOMPLETE: '数据不完整', NEEDS_HUMAN_REVIEW: '需要人工复核', PENDING_REVIEW: '待人工复核',
  CONFIRMED: '人工已确认', FALSE_POSITIVE: '人工判为误报', UNCERTAIN: '仍不确定',
}
const statusLabel = (status?: string | null) => status ? labels[status] ?? status : '状态未知'
const formatDate = (value?: string | null) => value ? value.replace('T', ' ').replace(/\.\d+.*$/, '').slice(0, 19) : '未记录'
const score = (value?: number | null) => value == null ? '未记录' : `${(value * 100).toFixed(1)}%`
const seconds = (value?: number | null) => value == null ? '未记录' : `${value.toFixed(2)} 秒`
const message = (error: unknown) => error instanceof Error ? error.message : '请求未完成，请重试'
const aborted = (error: unknown) => error instanceof Error && error.name === 'AbortError'
const activeAnalysis = (value?: string) => ['PENDING', 'RUNNING', 'PROCESSING', 'SUBMITTED'].includes(value ?? '')

const videos = ref<Video[]>([])
const page = ref(1)
const pageSize = 8
const total = ref(0)
const keyword = ref('')
const appliedKeyword = ref('')
const videoLoading = ref(false)
const videoError = ref('')
const selectedVideo = ref<Video | null>(null)
const analysis = ref<VideoAnalysis | null>(null)
const analysisLoading = ref(false)
const analysisError = ref('')
const analysisBusy = ref(false)
const pageCount = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
let videoListController: AbortController | undefined
let analysisController: AbortController | undefined
let pollTimer: ReturnType<typeof setTimeout> | undefined
let videoGeneration = 0

function stopVideo() {
  videoGeneration++
  analysisController?.abort()
  clearTimeout(pollTimer)
  pollTimer = undefined
  analysisLoading.value = false
  analysisBusy.value = false
}

function scheduleAnalysis(id: string, generation: number) {
  clearTimeout(pollTimer)
  if (tab.value === 'videos' && activeAnalysis(analysis.value?.status)) {
    pollTimer = setTimeout(() => void loadAnalysis(id, generation, false), 2500)
  }
}

async function loadAnalysis(id: string, generation: number, showLoading = true) {
  analysisController?.abort()
  const controller = new AbortController()
  analysisController = controller
  if (showLoading) analysisLoading.value = true
  analysisError.value = ''
  try {
    const result = await api.getAnalysis(id, controller.signal)
    if (generation !== videoGeneration || selectedVideo.value?.id !== id) return
    analysis.value = result
    scheduleAnalysis(id, generation)
  } catch (error) {
    if (!aborted(error) && generation === videoGeneration) analysisError.value = message(error)
  } finally {
    if (generation === videoGeneration && analysisController === controller) analysisLoading.value = false
  }
}

function selectVideo(video: Video) {
  stopVideo()
  selectedVideo.value = video
  analysis.value = null
  analysisError.value = ''
  void loadAnalysis(video.id, videoGeneration)
}

async function loadVideos(preferred?: Video) {
  videoListController?.abort()
  const controller = new AbortController()
  videoListController = controller
  videoLoading.value = true
  videoError.value = ''
  try {
    const result = await api.listVideos({ page: page.value, pageSize, keyword: appliedKeyword.value }, controller.signal)
    if (controller !== videoListController || controller.signal.aborted) return
    videos.value = result.items
    total.value = result.total
    page.value = result.page
    const match = result.items.find((video) => video.id === selectedVideo.value?.id)
    if (preferred) selectVideo(preferred)
    else if (match) selectedVideo.value = match
    else if (result.items[0]) selectVideo(result.items[0])
    else { stopVideo(); selectedVideo.value = null; analysis.value = null }
  } catch (error) {
    if (!aborted(error) && controller === videoListController) videoError.value = message(error)
  } finally {
    if (controller === videoListController) videoLoading.value = false
  }
}

function searchVideos() { page.value = 1; appliedKeyword.value = keyword.value.trim(); void loadVideos() }
function changePage(value: number) { page.value = value; void loadVideos() }

async function runAnalysis(retry = false) {
  const video = selectedVideo.value
  if (!video || analysisBusy.value) return
  stopVideo()
  const generation = videoGeneration
  const controller = new AbortController()
  analysisController = controller
  analysisBusy.value = true
  analysisError.value = ''
  try {
    const result = retry ? await api.retryAnalysis(video.id, controller.signal) : await api.startAnalysis(video.id, controller.signal)
    if (generation !== videoGeneration || selectedVideo.value?.id !== video.id) return
    analysis.value = result
    scheduleAnalysis(video.id, generation)
  } catch (error) {
    if (!aborted(error) && generation === videoGeneration) analysisError.value = message(error)
  } finally {
    if (generation === videoGeneration) analysisBusy.value = false
  }
}

const uploadOpen = ref(false)
const upload = reactive({ title: '', description: '' })
const uploadFile = ref<File | null>(null)
const uploadInput = ref<HTMLInputElement | null>(null)
const uploadBusy = ref(false)
const uploadError = ref('')
const uploadSuccess = ref('')
let uploadController: AbortController | undefined
function chooseFile(event: Event) { uploadFile.value = (event.target as HTMLInputElement).files?.[0] ?? null }
async function submitUpload() {
  uploadError.value = ''
  uploadSuccess.value = ''
  if (!upload.title.trim()) { uploadError.value = '请填写视频标题'; return }
  if (!uploadFile.value || !/\.mp4$/i.test(uploadFile.value.name)) { uploadError.value = '请选择 MP4 视频文件'; return }
  uploadController?.abort()
  const controller = new AbortController()
  uploadController = controller
  uploadBusy.value = true
  try {
    const result = await api.uploadVideo({ title: upload.title.trim(), description: upload.description, file: uploadFile.value }, controller.signal)
    if (controller.signal.aborted) return
    uploadSuccess.value = `“${result.title}”已上传，可开始分析。`
    upload.title = ''; upload.description = ''; uploadFile.value = null
    if (uploadInput.value) uploadInput.value.value = ''
    keyword.value = ''; appliedKeyword.value = ''; page.value = 1
    if (tab.value === 'videos') await loadVideos(result)
  } catch (error) {
    if (!aborted(error)) uploadError.value = message(error)
  } finally { if (controller === uploadController) uploadBusy.value = false }
}

const incidents = ref<IncidentSummary[]>([])
const incidentListLoading = ref(false)
const incidentListError = ref('')
const selectedCaseId = ref<string | null>(null)
const incident = ref<Incident | null>(null)
const incidentLoading = ref(false)
const incidentError = ref('')
const reviews = ref<ReviewState | null>(null)
const reviewLoading = ref(false)
const reviewError = ref('')
const reviewBusy = ref(false)
const reviewSuccess = ref('')
const reviewConflict = ref(false)
const draft = reactive({ reviewer: '', note: '', status: 'UNCERTAIN' as ReviewStatus, falseReason: 'unknown' as FalsePositiveReason, humanConfirmed: false })
const canReview = computed(() => !!incident.value && !incidentError.value && ['READY', 'INCOMPLETE'].includes(incident.value.status) && !!reviews.value)
let caseGeneration = 0
let incidentListController: AbortController | undefined
let incidentController: AbortController | undefined
let reviewController: AbortController | undefined
let submitController: AbortController | undefined
let runsController: AbortController | undefined
let runController: AbortController | undefined
let runGeneration = 0
let closeStream: (() => void) | undefined

function stopRun() {
  runGeneration++
  closeStream?.(); closeStream = undefined
  runController?.abort()
  agentBusy.value = false
}

function stopCase() {
  caseGeneration++
  incidentController?.abort(); reviewController?.abort(); submitController?.abort(); runsController?.abort()
  stopRun()
  incidentLoading.value = false; reviewLoading.value = false; reviewBusy.value = false; runsLoading.value = false
}

async function loadIncidents() {
  incidentListController?.abort()
  const controller = new AbortController()
  incidentListController = controller
  incidentListLoading.value = true
  incidentListError.value = ''
  try {
    const result = await api.listIncidents(controller.signal)
    if (controller !== incidentListController || controller.signal.aborted) return
    incidents.value = result
    if (!result.some((item) => item.id === selectedCaseId.value)) {
      if (result[0]) selectIncident(result[0].id)
      else { stopCase(); selectedCaseId.value = null; incident.value = null }
    }
  } catch (error) {
    if (!aborted(error) && controller === incidentListController) incidentListError.value = message(error)
  } finally { if (controller === incidentListController) incidentListLoading.value = false }
}

async function loadSnapshot(id = selectedCaseId.value, generation = caseGeneration) {
  if (!id) return
  incidentController?.abort()
  const controller = new AbortController()
  incidentController = controller
  incidentLoading.value = true; incidentError.value = ''
  try {
    const result = await api.getIncident(id, controller.signal)
    if (generation === caseGeneration && controller === incidentController && !controller.signal.aborted) incident.value = result
  } catch (error) {
    if (!aborted(error) && generation === caseGeneration) incidentError.value = message(error)
  } finally { if (controller === incidentController && generation === caseGeneration) incidentLoading.value = false }
}

async function loadReviews(id = selectedCaseId.value, generation = caseGeneration) {
  if (!id) return
  reviewController?.abort()
  const controller = new AbortController()
  reviewController = controller
  reviewLoading.value = true; reviewError.value = ''
  reviews.value = null
  try {
    const result = await api.listReviews(id, controller.signal)
    if (generation === caseGeneration && controller === reviewController && !controller.signal.aborted) reviews.value = result
  } catch (error) {
    if (!aborted(error) && generation === caseGeneration) reviewError.value = message(error)
  } finally { if (controller === reviewController && generation === caseGeneration) reviewLoading.value = false }
}

function selectIncident(id: string) {
  stopCase()
  selectedCaseId.value = id; incident.value = null; reviews.value = null
  runs.value = []; selectedRun.value = null
  incidentError.value = ''; reviewError.value = ''; agentError.value = ''
  reviewSuccess.value = ''; reviewConflict.value = false
  draft.note = ''; draft.status = 'UNCERTAIN'; draft.falseReason = 'unknown'; draft.humanConfirmed = false
  void loadSnapshot(id); void loadReviews(id); void loadRuns(id)
}

async function refreshReviewBase() {
  draft.humanConfirmed = false
  await Promise.all([loadReviews(), loadSnapshot()])
}

async function submitReview() {
  const current = incident.value
  if (!current || !reviews.value || reviewBusy.value || reviewLoading.value) return
  reviewError.value = ''; reviewSuccess.value = ''
  if (!draft.reviewer.trim() || !draft.note.trim() || !draft.humanConfirmed) {
    reviewError.value = '请填写复核人、复核依据，并勾选人工确认'; return
  }
  const generation = caseGeneration
  const controller = new AbortController()
  submitController = controller
  reviewBusy.value = true
  try {
    const result = await api.submitReview(current.id, {
      snapshotHash: current.snapshotHash, expectedReviewId: reviews.value.latestReviewId,
      status: draft.status, reviewer: draft.reviewer.trim(), note: draft.note.trim(),
      falsePositiveReason: draft.status === 'FALSE_POSITIVE' ? draft.falseReason : null,
      humanConfirmed: draft.humanConfirmed,
    }, controller.signal)
    if (generation !== caseGeneration || controller.signal.aborted) return
    reviews.value = result; reviewConflict.value = false
    reviewSuccess.value = '人工复核已保存，原始检测证据保持不变。'
    draft.note = ''; draft.humanConfirmed = false
  } catch (error) {
    if (generation !== caseGeneration || aborted(error)) return
    if (error instanceof ApiError && error.status === 409) {
      reviewConflict.value = true; draft.humanConfirmed = false
      await Promise.all([loadReviews(current.id, generation), loadSnapshot(current.id, generation)])
    } else reviewError.value = message(error)
  } finally { if (generation === caseGeneration) reviewBusy.value = false }
}

const runs = ref<AgentRun[]>([])
const runsLoading = ref(false)
const selectedRun = ref<AgentRun | null>(null)
const agentBusy = ref(false)
const agentError = ref('')
const report = computed(() => selectedRun.value?.trace?.output_json)

function recordRun(run: AgentRun) {
  const index = runs.value.findIndex((item) => item.id === run.id)
  if (index < 0) runs.value.unshift(run)
  else runs.value[index] = run
}

function followRun(run: AgentRun) {
  stopRun()
  selectedRun.value = run
  if (run.status !== 'PENDING') return
  const generation = caseGeneration
  const ticket = runGeneration
  try {
    closeStream = api.subscribeAgentRun(run.caseId, run.id, (updated) => {
      if (generation !== caseGeneration || ticket !== runGeneration || selectedRun.value?.id !== updated.id) return
      selectedRun.value = updated; recordRun(updated)
    }, (error) => {
      if (generation === caseGeneration && ticket === runGeneration) agentError.value = `${message(error)}。可点击“刷新运行状态”。`
    })
  } catch { agentError.value = '当前无法建立状态连接，请点击“刷新运行状态”查询。' }
}

async function loadRuns(id = selectedCaseId.value, generation = caseGeneration) {
  if (!id) return
  runsController?.abort()
  const controller = new AbortController()
  runsController = controller
  runsLoading.value = true; agentError.value = ''
  try {
    const result = await api.listAgentRuns(id, controller.signal)
    if (generation !== caseGeneration || controller !== runsController || controller.signal.aborted) return
    runs.value = result
    const current = result.find((run) => run.id === selectedRun.value?.id)
    if (current) followRun(current)
    else if (!selectedRun.value && result[0]) followRun(result[0])
  } catch (error) {
    if (!aborted(error) && generation === caseGeneration) agentError.value = message(error)
  } finally { if (generation === caseGeneration && controller === runsController) runsLoading.value = false }
}

async function startAgent() {
  const id = selectedCaseId.value
  if (!id || agentBusy.value) return
  stopRun()
  const generation = caseGeneration
  const ticket = runGeneration
  const controller = new AbortController()
  runController = controller
  agentBusy.value = true; agentError.value = ''
  try {
    const result = await api.startAgentRun(id, controller.signal)
    if (generation !== caseGeneration || ticket !== runGeneration || controller.signal.aborted) return
    recordRun(result); followRun(result)
  } catch (error) {
    if (!aborted(error) && generation === caseGeneration && ticket === runGeneration) agentError.value = message(error)
  } finally { if (generation === caseGeneration) agentBusy.value = false }
}

async function refreshRun() {
  const current = selectedRun.value
  if (!current) { await loadRuns(); return }
  stopRun()
  const generation = caseGeneration
  const ticket = runGeneration
  const controller = new AbortController()
  runController = controller
  agentBusy.value = true; agentError.value = ''
  try {
    const result = await api.getAgentRun(current.caseId, current.id, controller.signal)
    if (generation !== caseGeneration || ticket !== runGeneration || controller.signal.aborted) return
    recordRun(result); followRun(result)
  } catch (error) {
    if (!aborted(error) && generation === caseGeneration && ticket === runGeneration) agentError.value = message(error)
  } finally { if (generation === caseGeneration) agentBusy.value = false }
}

function chooseRun(event: Event) {
  const found = runs.value.find((run) => run.id === (event.target as HTMLSelectElement).value)
  if (found) { agentError.value = ''; followRun(found) }
}

function switchTab(value: Tab) {
  if (tab.value === value) return
  videoListController?.abort(); incidentListController?.abort(); stopVideo(); stopCase()
  videoLoading.value = false; incidentListLoading.value = false
  tab.value = value
  if (value === 'videos') {
    void loadVideos()
    if (selectedVideo.value) void loadAnalysis(selectedVideo.value.id, videoGeneration)
  } else {
    void loadIncidents()
    if (selectedCaseId.value) { void loadSnapshot(); void loadReviews(); void loadRuns() }
  }
}

async function tabKey(event: KeyboardEvent) {
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
  event.preventDefault()
  const next = event.key === 'Home' ? 'videos' : event.key === 'End' ? 'incidents' : tab.value === 'videos' ? 'incidents' : 'videos'
  switchTab(next)
  await nextTick()
  document.getElementById(`tab-${next}`)?.focus()
}

onMounted(() => void loadVideos())
onUnmounted(() => {
  videoListController?.abort(); incidentListController?.abort(); uploadController?.abort()
  stopVideo(); stopCase()
})
</script>

<template>
  <a class="skip-link" href="#workspace">跳到工作区</a>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7h18M6 3v8m12-8v8M8 15h8m-4-4v10M5 21h14" /></svg><span>UAV VIDEO</span><span class="brand-divider">巡检分析平台</span></div>
      <span class="topbar-note">检测 · 分析 · 人工复核</span>
    </div>
  </header>
  <main id="workspace" class="workspace">
    <p v-if="preview" class="notice" role="status">当前为浏览器测试样例，数据用于验证交互，不是生产检测结果</p>
    <header class="page-heading">
      <div><h1>{{ tab === 'videos' ? '视频任务工作台' : '事件复核工作台' }}</h1><p>管理视频分析任务，回看冻结证据并保存人工结论。</p></div>
      <button v-if="tab === 'videos'" class="button primary" :aria-expanded="uploadOpen" aria-controls="upload-panel" @click="uploadOpen = !uploadOpen"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6" /></svg>{{ uploadOpen ? '收起上传' : '上传视频' }}</button>
    </header>
    <nav class="tabs" role="tablist" aria-label="工作区切换" @keydown="tabKey">
      <button id="tab-videos" role="tab" :aria-selected="tab === 'videos'" :tabindex="tab === 'videos' ? 0 : -1" aria-controls="panel-videos" @click="switchTab('videos')">视频任务</button>
      <button id="tab-incidents" role="tab" :aria-selected="tab === 'incidents'" :tabindex="tab === 'incidents' ? 0 : -1" aria-controls="panel-incidents" @click="switchTab('incidents')">事件复核</button>
    </nav>

    <section v-if="tab === 'videos'" id="panel-videos" role="tabpanel" aria-labelledby="tab-videos">
      <section v-if="uploadOpen" id="upload-panel" class="upload-panel" aria-labelledby="upload-heading">
        <div class="section-heading"><div><h2 id="upload-heading">上传巡检视频</h2><p>选择 MP4 文件，上传后在任务详情中开始分析。</p></div></div>
        <form class="upload-form" @submit.prevent="submitUpload">
          <label>视频标题<input v-model="upload.title" name="title" maxlength="200" required :disabled="uploadBusy" /></label>
          <label>视频文件<input ref="uploadInput" type="file" name="file" accept="video/mp4,.mp4" required :disabled="uploadBusy" @change="chooseFile" /></label>
          <label class="span-full">描述（选填）<textarea v-model="upload.description" name="description" rows="2" maxlength="5000" :disabled="uploadBusy" /></label>
          <p v-if="uploadError" class="feedback error span-full" role="alert">{{ uploadError }}</p>
          <p v-if="uploadSuccess" class="feedback success span-full" role="status">{{ uploadSuccess }}</p>
          <div class="span-full"><button class="button primary" type="submit" :disabled="uploadBusy">{{ uploadBusy ? '正在上传…' : '保存视频' }}</button></div>
        </form>
      </section>
      <div class="workspace-grid">
        <section class="list-panel" aria-labelledby="video-list-heading" :aria-busy="videoLoading">
          <div class="panel-heading"><h2 id="video-list-heading">视频任务 <span class="count">{{ total }}</span></h2><button class="button compact" :disabled="videoLoading" @click="loadVideos()">刷新</button></div>
          <form class="search-form" role="search" @submit.prevent="searchVideos"><label class="sr-only" for="video-search">搜索视频</label><input id="video-search" v-model="keyword" type="search" placeholder="搜索标题或文件名" /><button class="button" type="submit" :disabled="videoLoading">搜索</button></form>
          <div v-if="videoError" class="state-message" role="alert"><p>{{ videoError }}</p><button class="button" @click="loadVideos()">重试加载</button></div>
          <div v-else-if="videoLoading && !videos.length" class="loading-state" role="status"><span class="skeleton" /><span class="skeleton" /><span class="skeleton" /><p>正在加载视频任务…</p></div>
          <div v-else-if="!videos.length" class="state-message"><h3>{{ appliedKeyword ? '没有匹配的视频' : '还没有视频任务' }}</h3><p>{{ appliedKeyword ? '尝试其他标题或文件名。' : '上传一段巡检视频，即可开始分析。' }}</p><button v-if="!appliedKeyword" class="button" @click="uploadOpen = true">上传视频</button></div>
          <ul v-else class="record-list">
            <li v-for="video in videos" :key="video.id"><button class="record-button" :class="{ selected: selectedVideo?.id === video.id }" :aria-pressed="selectedVideo?.id === video.id" @click="selectVideo(video)"><span class="record-title">{{ video.title }}</span><span class="record-meta">{{ video.originalFilename }}</span><span class="record-footer"><span>{{ formatDate(video.createdAt) }}</span><span class="record-link">查看详情</span></span></button></li>
          </ul>
          <nav class="pagination" aria-label="视频分页"><span>第 {{ page }} / {{ pageCount }} 页</span><div><button class="button compact" :disabled="page <= 1 || videoLoading" @click="changePage(page - 1)">上一页</button><button class="button compact" :disabled="page >= pageCount || videoLoading" @click="changePage(page + 1)">下一页</button></div></nav>
        </section>

        <section class="detail-panel" aria-labelledby="video-detail-heading">
          <div v-if="!selectedVideo" class="state-message detail-empty"><h2 id="video-detail-heading">选择一个视频任务</h2><p>在左侧选择视频，查看播放和分析状态。</p></div>
          <template v-else>
            <header class="detail-heading"><div><h2 id="video-detail-heading">{{ selectedVideo.title }}</h2><p>{{ selectedVideo.originalFilename }}</p></div><span class="badge" :class="{ danger: analysis?.status === 'FAILED' }">{{ statusLabel(analysis?.status) }}</span></header>
            <dl class="metadata"><div><dt>视频 ID</dt><dd>{{ selectedVideo.id }}</dd></div><div><dt>上传时间</dt><dd>{{ formatDate(selectedVideo.createdAt) }}</dd></div></dl>
            <p v-if="selectedVideo.description" class="description">{{ selectedVideo.description }}</p>
            <video :key="selectedVideo.id" class="video-player" controls preload="metadata" :src="`/media/videos/${encodeURIComponent(selectedVideo.id)}`" :aria-label="`${selectedVideo.title}原始视频`">当前浏览器不支持视频播放。</video>
            <section class="detail-section" :aria-busy="analysisLoading || analysisBusy">
              <div class="section-heading"><h3>烟雾分析</h3><button class="button compact" :disabled="analysisLoading || analysisBusy" @click="stopVideo(); loadAnalysis(selectedVideo.id, videoGeneration)">刷新状态</button></div>
              <p v-if="analysisLoading" class="muted" role="status">正在查询分析状态…</p>
              <p v-if="analysisError" class="feedback error" role="alert">{{ analysisError }}</p>
              <template v-if="analysis">
                <p v-if="activeAnalysis(analysis.status)" class="feedback info" role="status">{{ statusLabel(analysis.status) }}，每 2.5 秒更新状态。切换任务后停止跟踪此任务。</p>
                <p v-if="analysis.status === 'FAILED'" class="feedback error">{{ analysis.errorMessage || '分析未完成，请检查服务后重试。' }}</p>
                <dl v-if="analysis.status === 'COMPLETED'" class="metadata statistics"><div><dt>分析帧数</dt><dd>{{ analysis.frameCount ?? '未记录' }}</dd></div><div><dt>有效证据帧</dt><dd>{{ analysis.positiveFrameCount ?? '未记录' }}</dd></div><div><dt>首次检出</dt><dd>{{ seconds(analysis.firstDetectionSec) }}</dd></div><div><dt>最高检测分数</dt><dd>{{ score(analysis.maxConfidence) }}</dd></div></dl>
                <p v-if="analysis.status === 'COMPLETED'" class="muted">{{ analysis.smokeDetected ? '本批次检出疑似烟雾证据，仍需人工判断。' : '本批次未提供有效烟雾证据，不代表排除火情。' }}</p>
                <div class="action-row"><button v-if="analysis.status === 'NOT_STARTED'" class="button primary" :disabled="analysisBusy" @click="runAnalysis()">{{ analysisBusy ? '正在提交…' : '开始分析' }}</button><button v-if="analysis.status === 'FAILED'" class="button primary" :disabled="analysisBusy" @click="runAnalysis(true)">{{ analysisBusy ? '正在重试…' : '重试分析' }}</button><a v-if="analysis.annotatedVideoUrl" class="button" :href="analysis.annotatedVideoUrl" target="_blank" rel="noopener">查看标注视频</a><button v-if="analysis.status === 'COMPLETED'" class="button" @click="switchTab('incidents')">前往事件复核</button></div>
              </template>
            </section>
          </template>
        </section>
      </div>
    </section>

    <section v-else id="panel-incidents" role="tabpanel" aria-labelledby="tab-incidents">
      <div class="workspace-grid">
        <section class="list-panel" aria-labelledby="incident-list-heading" :aria-busy="incidentListLoading">
          <div class="panel-heading"><h2 id="incident-list-heading">冻结事件 <span class="count">{{ incidents.length }}</span></h2><button class="button compact" :disabled="incidentListLoading" @click="loadIncidents()">刷新</button></div>
          <p class="list-intro">选择事件，回看证据后独立保存人工结论。</p>
          <div v-if="incidentListError" class="state-message" role="alert"><p>{{ incidentListError }}</p><button class="button" @click="loadIncidents()">重试加载</button></div>
          <div v-else-if="incidentListLoading && !incidents.length" class="loading-state" role="status"><span class="skeleton" /><span class="skeleton" /><span class="skeleton" /><p>正在加载事件…</p></div>
          <div v-else-if="!incidents.length" class="state-message"><h3>还没有冻结事件</h3><p>完成视频分析并在原视频详情页建立事件后，在此回看与复核。</p><button class="button" @click="switchTab('videos')">查看视频任务</button></div>
          <ul v-else class="record-list"><li v-for="item in incidents" :key="item.id"><button class="record-button" :class="{ selected: selectedCaseId === item.id }" :aria-pressed="selectedCaseId === item.id" @click="selectIncident(item.id)"><span class="record-title">{{ item.videoTitle }}</span><span class="record-meta">事件 {{ item.id }}</span><span class="record-footer"><span>{{ statusLabel(item.status) }}<span v-if="item.simulation"> · 含模拟定位</span></span><span class="record-link">回看并复核</span></span></button></li></ul>
        </section>

        <article class="detail-panel" aria-labelledby="incident-detail-heading" :aria-busy="incidentLoading">
          <div v-if="incidentLoading && !incident" class="state-message" role="status"><h2 id="incident-detail-heading">正在读取冻结证据…</h2></div>
          <div v-else-if="incidentError && !incident" class="state-message" role="alert"><h2 id="incident-detail-heading">事件读取失败</h2><p>{{ incidentError }}</p><button class="button" @click="loadSnapshot()">重试读取</button></div>
          <div v-else-if="!incident" class="state-message detail-empty"><h2 id="incident-detail-heading">选择一个冻结事件</h2><p>先回看证据，再查看辅助分析并给出人工结论。</p></div>
          <template v-else>
            <header class="detail-heading"><div><h2 id="incident-detail-heading">{{ incident.videoTitle }}</h2><p>事件 {{ incident.id }}</p></div><span class="badge">{{ statusLabel(incident.status) }}</span></header>
            <p v-if="incidentError" class="feedback error" role="alert">{{ incidentError }} <button class="button compact" @click="loadSnapshot()">重试快照</button></p>
            <dl class="metadata"><div><dt>分析批次</dt><dd>{{ incident.analysisTaskId }}</dd></div><div><dt>冻结时间</dt><dd>{{ formatDate(incident.frozenAt) }}</dd></div></dl>
            <nav class="section-nav" aria-label="事件详情"><a href="#evidence">检测证据</a><a href="#agent">辅助分析</a><a href="#human-review">人工复核</a></nav>

            <section id="evidence" class="detail-section">
              <div class="section-heading"><h3>检测证据</h3><span class="muted">{{ incident.evidence.length }} 帧冻结证据</span></div>
              <p class="section-description">{{ incident.smokeDetected ? '疑似烟雾证据，非火灾确认。检测分数用于回看模型输出，不代表火灾概率。' : '本批次没有有效烟雾证据，不代表排除火情。' }}</p>
              <EvidenceChart :evidence="incident.evidence" />
              <div v-if="incident.evidence.length" class="keyframes"><figure v-for="item in incident.evidence.filter(e => e.maxKeyframeUrl || e.firstKeyframeUrl || e.lastKeyframeUrl).slice(0, 3)" :key="item.id"><a :href="item.videoEvidenceUrl" target="_blank" rel="noopener"><img :src="item.maxKeyframeUrl || item.firstKeyframeUrl || item.lastKeyframeUrl || ''" :alt="`视频${seconds(item.videoTimeSec)}的冻结烟雾检测帧`" loading="lazy" /></a><figcaption>{{ seconds(item.videoTimeSec) }} · 检测分数 {{ score(item.confidence) }}<span>回看视频证据</span></figcaption></figure></div>
              <div class="location-summary"><h4>定位与复查航点</h4><span v-if="incident.simulation || incident.location?.simulation" class="badge warning">模拟定位数据</span><p v-if="incident.location?.geolocated">目标坐标：{{ incident.location.targetLatitude }}, {{ incident.location.targetLongitude }}。复查航点草案 {{ incident.waypoints.length }} 个，未向无人机下发任务。</p><p v-else class="muted">此事件尚无可用目标定位，仍可根据视频证据进行人工复核。</p></div>
              <p v-if="incident.missingDataCodes.length" class="feedback warning">缺失数据：{{ incident.missingDataCodes.join('、') }}</p>
              <details class="audit-details"><summary>查看快照标识与来源</summary><dl class="metadata"><div><dt>快照版本</dt><dd>{{ incident.snapshotVersion }}</dd></div><div class="span-full"><dt>快照哈希</dt><dd class="hash">{{ incident.snapshotHash }}</dd></div><div><dt>源视频</dt><dd>{{ incident.originalFilename }}</dd></div></dl></details>
            </section>

            <section id="agent" class="detail-section" :aria-busy="runsLoading || agentBusy">
              <div class="section-heading"><div><h3>Agent 辅助分析</h3><p>基于冻结证据生成报告，人工结论单独保存。</p></div><button class="button" :disabled="agentBusy || selectedRun?.status === 'PENDING' || !['READY', 'INCOMPLETE'].includes(incident.status)" @click="startAgent()">{{ agentBusy ? '正在请求…' : '开始辅助分析' }}</button></div>
              <div class="run-toolbar"><label for="run-history">运行历史<select id="run-history" :value="selectedRun?.id || ''" :disabled="!runs.length || agentBusy" @change="chooseRun"><option v-if="!runs.length" value="">暂无运行记录</option><option v-for="run in runs" :key="run.id" :value="run.id">{{ formatDate(run.createdAt) }} · {{ statusLabel(run.status) }} · {{ run.id }}</option></select></label><button class="button" :disabled="agentBusy || runsLoading" @click="refreshRun()">刷新运行状态</button></div>
              <p v-if="runsLoading" class="muted" role="status">正在加载运行记录…</p>
              <p v-if="agentError" class="feedback error" role="alert">{{ agentError }}</p>
              <p v-if="!runs.length && !runsLoading && !agentError" class="muted">此事件尚未运行辅助分析，可先回看证据或直接填写人工复核。</p>
              <template v-if="selectedRun">
                <p class="run-status" role="status">{{ statusLabel(selectedRun.status) }}<span v-if="selectedRun.status === 'PENDING'"> · 正在接收运行状态</span></p>
                <p v-if="selectedRun.status === 'FAILED'" class="feedback warning">本次辅助分析未完成，可检查服务后重新开始；人工复核仍可继续。</p>
                <template v-if="report">
                  <p class="feedback" :class="selectedRun.trace?.degraded ? 'warning' : 'info'">{{ selectedRun.trace?.degraded ? '模型分析未采用，当前展示规则报告。' : selectedRun.trace?.cache_hit ? '复用此前已校验报告，本次未调用模型。' : selectedRun.trace?.model_provider === 'rules' ? '规则报告：根据后端证据整理，未调用大模型。' : '模型辅助报告：依据冻结证据生成，仍需人工复核。' }}</p>
                  <h4>事件摘要</h4><p>{{ report.incident_summary }}</p><h4>辅助判断</h4><p>{{ report.suspected_fire_assessment }}</p>
                  <p v-if="report.location_summary">{{ report.location_summary }}</p>
                  <h4 v-if="report.recommended_actions.length">建议复查</h4><ul v-if="report.recommended_actions.length" class="report-list"><li v-for="(item, index) in report.recommended_actions" :key="index">{{ item }}</li></ul>
                  <details class="audit-details"><summary>查看依据、缺失项与运行轨迹</summary><h4>证据依据</h4><ul class="report-list"><li v-for="(item, index) in report.evidence_reasoning" :key="index">{{ item }}</li></ul><h4>不确定性与缺失数据</h4><ul class="report-list"><li v-for="(item, index) in [...report.uncertainties, ...report.missing_data]" :key="index">{{ item }}</li></ul><pre>{{ JSON.stringify(selectedRun.trace, null, 2) }}</pre></details>
                </template>
              </template>
            </section>

            <section id="human-review" class="detail-section" :aria-busy="reviewLoading || reviewBusy">
              <div class="section-heading"><div><h3>人工复核</h3><p>当前结论：<strong>{{ statusLabel(reviews?.status) }}</strong></p></div><button class="button compact" :disabled="reviewLoading || reviewBusy" @click="loadReviews()">刷新记录</button></div>
              <p v-if="reviewLoading" class="muted" role="status">正在读取最新复核记录…</p>
              <p v-if="reviewConflict" class="feedback warning" role="alert">复核记录或快照已变化。已保留你的草稿{{ reviewLoading || incidentLoading ? '，正在读取最新记录。' : '，请核对下方最新历史，重新勾选人工确认后再提交。' }}</p>
              <button v-if="reviewConflict" class="button" :disabled="reviewLoading || incidentLoading || reviewBusy" @click="refreshReviewBase()">加载最新复核记录</button>
              <p v-if="reviewError" class="feedback error" role="alert">{{ reviewError }}</p><p v-if="reviewSuccess" class="feedback success" role="status">{{ reviewSuccess }}</p>
              <p v-if="!canReview && !reviewLoading" class="muted">读取到已冻结快照和最新复核状态后，才能提交人工结论。</p>
              <form class="review-form" @submit.prevent="submitReview">
                <fieldset :disabled="!canReview || reviewBusy || reviewLoading || incidentLoading"><legend class="sr-only">人工复核结论</legend>
                  <div class="form-grid"><label>复核人<input v-model="draft.reviewer" name="reviewer" maxlength="80" autocomplete="name" required /></label><label>复核结论<select v-model="draft.status" name="reviewStatus"><option value="UNCERTAIN">仍不确定，需要复查</option><option value="CONFIRMED">人工确认疑似火情</option><option value="FALSE_POSITIVE">人工判为误报</option></select></label></div>
                  <label v-if="draft.status === 'FALSE_POSITIVE'">误报原因<select v-model="draft.falseReason" name="falsePositiveReason"><option value="cloud">云层</option><option value="fog">雾气</option><option value="reflection">反光</option><option value="building">建筑物</option><option value="vegetation">植被</option><option value="unknown">其他或尚未确定</option></select></label>
                  <label>复核说明<textarea v-model="draft.note" name="reviewNote" rows="3" maxlength="1000" placeholder="记录关键帧、现场信息或需要继续核实的内容" required /></label>
                  <label class="checkbox-label"><input v-model="draft.humanConfirmed" type="checkbox" name="humanConfirmed" aria-label="复核确认" required /><span>我已核对冻结证据及最新复核记录，以上结论由本人作出。</span></label>
                  <div class="review-submit"><button class="button primary" type="submit" :disabled="!draft.humanConfirmed">{{ reviewBusy ? '正在保存…' : '追加复核记录' }}</button><span class="muted">保存为新记录，保留历史结论。</span></div>
                </fieldset>
              </form>
              <details class="audit-details" :open="reviewConflict"><summary>复核历史（{{ reviews?.history.length ?? 0 }}）</summary><p v-if="!reviews?.history.length" class="muted">尚无人工复核记录。</p><ol v-else class="review-history"><li v-for="item in reviews.history" :key="item.id"><div class="history-heading"><strong>{{ statusLabel(item.status) }}</strong><span>{{ item.reviewer }} · {{ formatDate(item.createdAt) }}</span></div><p>{{ item.note }}</p><small>复核记录 {{ item.id }}<span v-if="item.simulation"> · 含模拟数据</span></small></li></ol></details>
            </section>
          </template>
        </article>
      </div>
    </section>
    <footer class="workspace-footer">检测结果与辅助报告供复核参考，最终结论由人工记录。</footer>
  </main>
</template>
