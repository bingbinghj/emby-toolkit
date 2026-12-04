<!-- Music layouts and controls adapted from MoviePilot-Frontend v3 db17d9c (MIT). -->
<script setup>
import { computed, inject, onMounted, onBeforeUnmount, ref, watch } from 'vue';
import { useElementBounding, useTimeoutFn, useWindowSize } from '@vueuse/core';
import axios from 'axios';
import { useDisplay } from 'vuetify';
import { useRouter } from 'vue-router';
import { useTaskStatus } from '@/composables/useTaskStatus';
import DialogCloseBtn from '@/components/theme/DialogCloseBtn.vue';
import MusicCard from './MusicCard.vue';
import MusicFileBrowser from './MusicFileBrowser.vue';
import MusicLibraryPath from './MusicLibraryPath.vue';
import MusicFolderTracks from './MusicFolderTracks.vue';
import MusicTagEditor from './MusicTagEditor.vue';
import MusicSongPreview from './MusicSongPreview.vue';
import MusicArtistCard from './MusicArtistCard.vue';
import MusicDoubanFilters from './MusicDoubanFilters.vue';
import MusicTrackList from './MusicTrackList.vue';
import MusicDetailLayout from './MusicDetailLayout.vue';
import MusicPreview from './MusicPreview.vue';
import MusicCorrectionDialog from './MusicCorrectionDialog.vue';
import MusicIdSelector from './MusicIdSelector.vue';
import MusicExploreFilters from './MusicExploreFilters.vue';
import MusicRecognitionCachePanel from './MusicRecognitionCachePanel.vue';
import MusicReleaseSelect from './MusicReleaseSelect.vue';
import MusicProcessingOptions from './MusicProcessingOptions.vue';
import { groupMusicPreview } from './previewState';
import { musicSources, streamingSources, sourceLabel, formatMusicDuration, musicReleaseError } from './utils';

const router = useRouter(), { smAndDown } = useDisplay();
const openRealtimeLogs = inject('openRealtimeLogs');
// 沿用媒体整理的可视高度计算，列表滚动时分页保留在内容区底部。
const pageElement=ref(null), contentBottomInset=ref(24);
const {top:pageTop}=useElementBounding(pageElement);
const {width:viewportWidth,height:viewportHeight}=useWindowSize();
const libraryHeight=computed(()=>Math.max(0,viewportHeight.value-Math.max(0,pageTop.value)-contentBottomInset.value));
watch([pageElement,viewportWidth,viewportHeight],()=>{
  const layout=pageElement.value?.closest('.layout-page-content');
  if(layout)contentBottomInset.value=parseFloat(getComputedStyle(layout).paddingBottom) || 0;
},{flush:'post'});
const { backgroundTaskStatus, refreshTaskStatus } = useTaskStatus();
const directory = ref(''), exploreMore = ref(false), folderTracks = ref([]);
const tab = ref('library'), query = ref(''), items = ref([]), total = ref(0), page = ref(1), pageSize = ref(50);
const loading = ref(false), error = ref(''), selected = ref([]);
const exploreSource = ref('musicbrainz'), doubanParams=ref({tags:'流行',douban_sort:'U',with_cover:false});
const streamParams = ref({chart:'',region:'cn'}), charts = ref([]), songPreview = ref(null), editorFocus = ref('');
const isStreaming = computed(()=>streamingSources.some(item=>item.value===exploreSource.value));
const detailAlbum=ref(null);
const detailOpen = ref(false), detail = ref(null), detailKind = ref('recording'), detailError = ref(''), detailBusy = ref(false), related = ref([]), editions = ref([]), release = ref('');
const editorOpen = ref(false), editor = ref(null), editorError = ref('');
const actionOpen = ref(false), action = ref('rescrape'), actionPaths = ref([]), selection = ref(null), selectorOpen = ref(false);
const musicType=ref('album'), trackMatch=ref('strict'), cueEnable=ref(true), collectionRoot=ref(null);
const resultOpen=ref(false), resultData=ref(null);
const resultVisible=ref(false);
const resultTimeout=useTimeoutFn(()=>{resultVisible.value=false;},5000,{immediate:false});
watch(resultData,result=>{
  resultTimeout.stop();
  resultVisible.value=Boolean(result);
  if(result)resultTimeout.start();
});
const previewOpen = ref(false), preview = ref(null), previewTask = ref(''), taskId = ref(''), taskState = ref(null), taskError = ref('');
const exploreParams=ref({mode:'chart',entity:'album',range_name:'this_month'}), artistType=ref('album'), relatedPage=ref(1), relatedBusy=ref(false), relatedArtists=ref([]), relatedLabel=ref('相关专辑');
const selectedCache=ref([]);
const cacheConfirm = ref(false), submitting = ref(false), corrections = ref({}), correctionGroup = ref(null), selectorSource = ref('musicbrainz');
const requestCacheCount = ref(0), cacheBusy = ref(false);
const previewGroups = computed(() => groupMusicPreview(preview.value?.items || []));
let request = 0, detailRequest = 0, relatedRequest = 0, editorRequest = 0, polling, active = true;
const busy = computed(() => Boolean(taskId.value || submitting.value));
const pages = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)));
const actionLabel = computed(() => ({ rescrape: '重新刮削', edit: '保存标签' })[action.value]);
const releaseLoading=ref(false),releaseLoadError=ref('');
const selectedReleaseError=computed(()=>releaseLoadError.value || musicReleaseError(selection.value));
const canExecute = computed(() => preview.value?.items?.length > 0 && preview.value.items.every(item => item.success) && !busy.value);
const detailFacts=computed(()=>{const d=detail.value || {};return [['类型',d.artist_type || d.metadata_category || d.album_type],['专辑',d.album],['专辑艺术家',d.album_artist],['发行日期',d.release_date || d.year],['曲目数',d.total_tracks],['碟数',d.total_discs],['时长',formatMusicDuration(d.duration)],['曲序',d.track_number],['ISRC',d.isrc],['播放次数',d.listen_count],['评分',d.rating],['评分人数',d.rating_votes],['地区',d.area || d.country],['活动时间',d.life_span],['性别',d.gender],['别名',d.aliases?.slice(0,6).join('、')],[`${sourceLabel(d.media_source)} ID`,d.media_id]].filter(([,value])=>value);});
const failure = cause => cause.response?.data?.message || cause.message || '音乐操作失败';
const api = async (operation, body = {}) => (await axios.post(`/api/music/query/${operation}`, body, { timeout: 190000 })).data;

async function load() {
  const version = ++request;
  loading.value = true; error.value = '';
  try {
    let result;
    if (tab.value === 'library') result = (await axios.get('/api/music/library', { params: { directory:directory.value, query: query.value, page: page.value, page_size: pageSize.value } })).data;
    else if (tab.value === 'explore') result = await api('explore', { ...(isStreaming.value ? streamParams.value : exploreSource.value==='musicbrainz' ? exploreParams.value : doubanParams.value), source:exploreSource.value, page: page.value, count:30 });
    else result = await api('cache');
    if (!active || version !== request) return;
    items.value = result.items || []; total.value = result.total ?? items.value.length; exploreMore.value = result.has_more ?? items.value.length >= 30;
    if(tab.value==='cache')requestCacheCount.value=Number(result.request_cache_count || 0);
    if(tab.value==='explore' && isStreaming.value){charts.value=result.charts || [];streamParams.value.chart=result.chart || '';}
    if(tab.value==='library'){folderTracks.value=result.tracks || items.value.filter(item=>item.type!=='dir' && item.is_audio!==false);}
    selected.value = [];
    if (Object.keys(result.errors || {}).length) error.value = Object.entries(result.errors).map(([source, text]) => `${sourceLabel(source)}：${text}`).join('；');
  } catch (cause) { if (active && version === request) { error.value = failure(cause); items.value = []; folderTracks.value=[]; total.value = 0; } }
  finally { if (active && version === request) loading.value = false; }
}
function search() { page.value = 1; load(); }
function exploreChanged(params) {exploreParams.value=params; search();}
function doubanChanged(params) {doubanParams.value=params; search();}
function navigateDirectory(path) { directory.value=path; query.value=''; page.value=1; load(); }
async function openAction(operation, paths = selected.value) {
  if (busy.value) return;
  submitting.value = true; taskError.value = '';
  try {
    const result = await api('selection',{paths});
    if (!active) return;
    musicType.value='album'; trackMatch.value='strict'; collectionRoot.value=result.collection_root || null; cueEnable.value=result.cue_enable !== false;
    releaseLoadError.value=''; releaseLoading.value=false;
    action.value = operation; actionPaths.value = result.paths; selection.value = null; corrections.value = {}; actionOpen.value = true;
  } catch(cause) { if(active) taskError.value=failure(cause); }
  finally { if(active) submitting.value=false; }
}
async function openEditor(item) {
  const version = ++editorRequest;
  songPreview.value = null; editorFocus.value = item.editField || '';
  editorOpen.value = true; editor.value = null; editorError.value = '';
  try { const value = await api('inspect', { path: item.path }); if (active && version === editorRequest) editor.value = value; }
  catch (cause) { if (active && version === editorRequest) editorError.value = failure(cause); }
}
async function openDetail(item, selectedRelease) {
  const version = ++detailRequest;
  relatedRequest++; relatedBusy.value = false;
  detailOpen.value = true; detail.value = null; detailAlbum.value=null; detailBusy.value = true; detailError.value = ''; related.value = []; relatedArtists.value=[]; relatedPage.value=1; artistType.value='album';
  const source = item.media_source, id = item.media_id, type = item.music_type || 'recording';
  if(streamingSources.some(entry=>entry.value===source)){
    detail.value=item;detailKind.value='recording';editions.value=[];release.value='';detailBusy.value=false;return;
  }
  try {
    const result = await api('detail', { source, id, kind: type, release: selectedRelease });
    if (!active || version !== detailRequest) return;
    if (!result) throw new Error('没有找到音乐详情');
    detail.value = { ...result, music_type: type }; detailKind.value = type;
    editions.value = result.releases?.length ? result.releases : selectedRelease ? editions.value : [];
    release.value = result.musicbrainz_release_id || '';
    if(type==='recording' && result.album_id){const album=await api('detail',{source,id:result.album_id,kind:'album'}); if(active && version===detailRequest) detailAlbum.value=album;}
    const artistId = type==='artist' ? id : ['musicbrainz','theaudiodb'].includes(source) ? result.artist_ids?.find(Boolean) : undefined;
    relatedLabel.value = artistId ? '艺术家作品' : '相关专辑';
    if (artistId || type === 'album') {
      const relatedVersion = ++relatedRequest;
      const more = await api('related', { source, id:artistId || id, kind:artistId ? 'artist_albums' : 'album', album_type:type==='artist' ? artistType.value : undefined });
      if (active && version === detailRequest && relatedVersion === relatedRequest) related.value = more.items || [];
      if(artistId && source==='musicbrainz'){const extra=await api('related',{source,id:artistId,kind:'artist'}); if(active && version===detailRequest) relatedArtists.value=extra.items||[];}
    }
  } catch (cause) { if (active && version === detailRequest) detailError.value = failure(cause); }
  finally { if (active && version === detailRequest) detailBusy.value = false; }
}
async function loadArtistAlbums(reset=false) {
  if(reset) relatedPage.value=1;
  const version=detailRequest, requestId=++relatedRequest, artist=detail.value;
  relatedBusy.value=true;
  try { const result=await api('related',{source:artist.media_source,id:artist.media_id,kind:'artist_albums',page:relatedPage.value,album_type:artistType.value}); if(active && version===detailRequest && requestId===relatedRequest) related.value=result.items||[]; }
  catch(cause){if(active && version===detailRequest && requestId===relatedRequest) detailError.value=failure(cause);}
  finally{if(version===detailRequest && requestId===relatedRequest)relatedBusy.value=false;}
}
function chooseMusic(item) { selection.value = {media_source: selectorSource.value, media_id:item.id, music_type:item.music_type || musicType.value}; selectorOpen.value = false; }
function correctGroup(chosen) {
  const directory = correctionGroup.value.items[0].music.group_directory;
  corrections.value = {...corrections.value, [directory]: {...chosen, music_type:'album'}};
  correctionGroup.value = null;
  submit('preview', {operation:preview.value.operation, paths:preview.value.items.map(row=>row.path), selection:selection.value, selections:corrections.value, previous_preview_task_id:previewTask.value, music_type:preview.value.music_type, music_track_match:preview.value.music_track_match, music_cue_enable:preview.value.music_cue_enable, collection_root:preview.value.collection_root});
}
async function submit(operation, body) {
  if (busy.value) return;
  submitting.value = true; taskError.value = ''; resultData.value=null;
  try {
    const { data } = await axios.post(`/api/music/jobs/${operation}`, body, {backgroundTaskPolling:false});
    if (typeof data.task_id !== 'string' || !data.task_id.trim()) throw new Error('未取得音乐任务编号，请重试');
    taskId.value = data.task_id; sessionStorage.setItem('etk.music.task', data.task_id); taskState.value = { current_action: operation === 'scan' ? '扫描本地音乐库' : operation === 'preview' ? '正在生成预览' : '处理所选音乐', state: 'running' };
    actionOpen.value = false; previewOpen.value = false;
    if(operation !== 'preview') editorOpen.value = false;
    preview.value = null; previewTask.value = '';
    refreshTaskStatus(); poll();
  } catch (cause) { taskError.value = failure(cause); }
  finally { submitting.value = false; }
}
function viewLogs() { resultOpen.value = false; openRealtimeLogs(); }
async function poll() {
  clearTimeout(polling);
  if (!active || !taskId.value) return;
  const id = taskId.value;
  try {
    const { data } = await axios.get(`/api/tasks/result/${id}`);
    if (!active || id !== taskId.value) return;
    taskState.value = data; taskError.value = '';
    if (['completed', 'completed_with_warnings', 'failed', 'cancelled'].includes(data.state)) {
      taskId.value = '';
      sessionStorage.removeItem('etk.music.task');
      if (data.result?.preview) { preview.value = data.result.preview; previewTask.value = id; corrections.value=preview.value.selections || {}; selection.value=preview.value.selection || null; previewOpen.value = true; }
      else {
        resultData.value=data.result; sessionStorage.removeItem('etk.music.task');
        if (data.state === 'failed') taskError.value = data.result?.error || data.message || '音乐任务失败';
        const moved = data.result?.items?.filter(item => item.success && item.target && item.target !== item.path) || [];
        if (moved.length) {
          selected.value = [];
          const destinations = [...new Set(moved.map(item => item.target.split('/').slice(0,-1).join('/')))];
          directory.value = destinations.length === 1 ? destinations[0] : '';
          query.value = '';
          page.value = 1;
          songPreview.value = null;
        }
        await load();
      }
      return;
    }
  } catch (cause) { if (active && id === taskId.value) { if(cause.response?.status===404){taskId.value='';sessionStorage.removeItem('etk.music.task');taskError.value=editorOpen.value ? '预览任务已失效，请重新预览后保存' : '';}else taskError.value = failure(cause); } }
  if (active && taskId.value) polling = setTimeout(poll, 1500);
}
function previewAction() { if(selectedReleaseError.value){taskError.value=selectedReleaseError.value;return;} if(selection.value?.musicbrainz_release_id)selection.value.musicbrainz_release_id=selection.value.musicbrainz_release_id.trim().toLowerCase(); submit('preview', { operation: action.value, paths: actionPaths.value, selection: selection.value, selections:corrections.value, music_type:musicType.value, music_track_match:trackMatch.value, music_cue_enable:cueEnable.value, collection_root:collectionRoot.value }); }
function saveEditor(metadata, options) { action.value = 'edit'; submit('preview', { operation: 'edit', paths: [metadata.path], metadata, ...options }); }
async function updateCache(body) {
  if(cacheBusy.value)return;
  const version=++request;
  cacheBusy.value=true;loading.value=true;error.value='';
  try {
    const result=await api('cache',body);
    cacheConfirm.value=false;
    if(!active || version!==request || tab.value!=='cache')return;
    items.value=result.items || [];total.value=items.value.length;
    requestCacheCount.value=Number(result.request_cache_count || 0);selectedCache.value=[];
  } catch(cause) {if(active && version===request)error.value=failure(cause);}
  finally {cacheBusy.value=false;if(active && version===request)loading.value=false;}
}
function clearSelectedCache() {return updateCache({keys:selectedCache.value});}
function clearCache(key) {return updateCache(key ? {key} : {clear:true});}
watch(musicType, () => {selection.value=null; trackMatch.value='strict'; releaseLoadError.value=''; releaseLoading.value=false;});
watch(exploreSource, () => {exploreParams.value={mode:'chart',entity:'album',range_name:'this_month'};doubanParams.value={tags:'流行',douban_sort:'U',with_cover:false};streamParams.value={chart:'',region:'cn'};charts.value=[]; if(tab.value==='explore')search();});
watch(tab, () => { query.value = ''; page.value = 1; selected.value = []; selectedCache.value=[]; load(); });
watch(backgroundTaskStatus, status => {
  if (!taskId.value && status.is_running && status.task_id && /音乐/.test(status.current_action || '')) { taskId.value = status.task_id; poll(); }
});
onMounted(() => { load(); const pending = sessionStorage.getItem('etk.music.task'); if (pending && !['undefined','null'].includes(pending)) {taskId.value=pending; poll();} else sessionStorage.removeItem('etk.music.task'); });
onBeforeUnmount(() => { active = false; request++; detailRequest++; editorRequest++; clearTimeout(polling); });
</script>

<template>
  <div ref="pageElement" class="mp-page music-page-shell" :class="{'music-page-shell--library':tab==='library'}" :style="tab==='library' ? {blockSize:`${libraryHeight}px`} : undefined">
    <div class="music-toolbar"><VTabs v-model="tab" color="primary" show-arrows><VTab value="library">音乐库</VTab><VTab value="explore">探索</VTab><VTab value="cache">识别缓存</VTab></VTabs><VSpacer /><VBtn icon="mdi-cog-outline" variant="text" aria-label="音乐设置" @click="router.push('/settings/general?tab=music')" /></div>
    <div v-if="tab !== 'explore'" class="music-toolbar my-4">
      <VTextField :mobile-layout="false" v-if="tab !== 'cache'" v-model="query" :label="tab === 'library' ? '搜索音乐库' : '搜索音乐资料'" :placeholder="tab === 'library' ? '歌名、艺术家、专辑或文件名' : '单曲、专辑、艺术家'" prepend-inner-icon="mdi-magnify" variant="solo" flat rounded="pill" clearable hide-details @keyup.enter="search" @click:clear="query = ''; search()"><template #append-inner><VBtn icon="mdi-magnify" variant="text" aria-label="搜索音乐" :loading="loading" @click="search" /></template></VTextField>
      <VBtn v-if="tab === 'library'" prepend-icon="mdi-folder-sync-outline" variant="tonal" :disabled="busy" @click="submit('scan', {})">扫描音乐库</VBtn>
      <VTextField v-if="tab === 'cache'" v-model="query" label="搜索识别缓存" prepend-inner-icon="mdi-magnify" hide-details clearable /><VBtn v-if="tab==='cache' && selectedCache.length" color="error" variant="tonal" :disabled="loading || cacheBusy" @click="clearSelectedCache">删除选中缓存</VBtn>
      <VBtn v-if="tab === 'cache'" color="error" variant="tonal" prepend-icon="mdi-delete-outline" :disabled="loading || cacheBusy || (!items.length && !requestCacheCount)" @click="cacheConfirm = true">清空识别缓存</VBtn>
      <VBtn v-if="preview && !busy" variant="tonal" @click="previewOpen = true">查看预览</VBtn><VBtn icon="mdi-refresh" variant="text" aria-label="刷新音乐" :loading="loading" @click="load" />
    </div>
    <section v-if="tab === 'explore'" class="my-4" aria-label="音乐探索筛选"><div class="app-filter-bar">
      <div class="app-filter-row"><VLabel class="app-filter-label">来源</VLabel><VChipGroup column color="primary" v-model="exploreSource" mandatory class="music-source-chips app-filter-chips"><VChip value="musicbrainz" filter tile>MusicBrainz</VChip><VChip value="doubanmusic" filter tile>豆瓣音乐</VChip><VChip v-for="source in streamingSources" :key="source.value" :value="source.value" filter tile>{{ source.title }}</VChip></VChipGroup></div>
      <div v-if="error" class="d-flex ga-2 mb-3"><VBtn variant="tonal" :loading="loading" @click="load">重试</VBtn><VBtn v-if="exploreSource==='musicbrainz'" variant="text" @click="exploreSource='doubanmusic'">豆瓣音乐</VBtn></div>
      </div>
      <MusicExploreFilters v-if="exploreSource === 'musicbrainz'" @change="exploreChanged" />
      <MusicDoubanFilters v-else-if="exploreSource === 'doubanmusic'" @change="doubanChanged" />
      <div v-else class="app-filter-bar">
        <div class="app-filter-row"><VLabel class="app-filter-label">榜单</VLabel><VChipGroup column color="primary" v-model="streamParams.chart" mandatory class="streaming-chart-chips app-filter-chips" @update:model-value="search"><VChip v-for="chart in charts" :key="chart.value" :value="chart.value" filter tile>{{ chart.title }}</VChip></VChipGroup></div>
        <div v-if="exploreSource==='apple'" class="app-filter-row"><VLabel class="app-filter-label">地区</VLabel><VChipGroup column color="primary" v-model="streamParams.region" mandatory class="app-filter-chips" @update:model-value="search"><VChip v-for="region in [{title:'中国大陆',value:'cn'},{title:'中国香港',value:'hk'},{title:'中国台湾',value:'tw'},{title:'美国',value:'us'},{title:'日本',value:'jp'},{title:'韩国',value:'kr'},{title:'英国',value:'gb'}]" :key="region.value" :value="region.value" filter tile>{{ region.title }}</VChip></VChipGroup></div>
      </div>
    </section>
    <VAlert v-if="error || taskError" type="error" variant="tonal" class="my-3">{{ error || taskError }}</VAlert>
    <VAlert v-if="taskId" type="info" variant="tonal" class="my-3"><div class="music-toolbar"><span>{{ taskState?.current_action }} · {{ taskState?.message }}</span><VSpacer /><VBtn variant="text" @click="viewLogs">查看日志</VBtn></div><VProgressLinear class="mt-2" :model-value="taskState?.progress" :indeterminate="!taskState?.progress_known" /></VAlert>
    <VAlert v-if="resultVisible && resultData && !busy" :type="resultData.failed || resultData.warning_details?.length ? 'warning' : 'success'" variant="tonal" class="my-3"><div class="music-toolbar"><span>{{ resultData.message }}</span><VSpacer /><VBtn variant="text" @click="resultOpen=true">查看详情</VBtn></div></VAlert>
    <template v-if="tab === 'library'">
      <MusicLibraryPath :directory="directory" :loading="loading" @navigate="navigateDirectory" />
      <div class="music-workbench">
        <div class="music-workbench-files">
      <MusicFileBrowser v-model:selected="selected" :items="items" :directory="directory" :searching="!!query" :loading="loading" :busy="busy" @navigate="navigateDirectory" @edit="openEditor" @preview="songPreview=$event" @rescrape="openAction('rescrape', $event)" />

        </div>
        <MusicFolderTracks :searching="!!query" :items="folderTracks" :directory="directory" :loading="loading" :busy="busy" @edit="openEditor" @preview="songPreview=$event" />
      </div>
        <footer role="contentinfo" class="music-library-footer mp-workbench-pagination" aria-label="音乐库分页">
          <VSelect :mobile-layout="false" v-model="pageSize" :items="[25,50,100,500,1000]" density="compact" variant="solo" flat rounded="pill" hide-details aria-label="每页条数" title="每页条数" class="music-page-size" @update:model-value="search" />
          <span class="music-pagination-info text-medium-emphasis num">{{ total ? (page-1)*pageSize+1 : 0 }} - {{ Math.min(page*pageSize,total) }} / {{ total }}</span>
          <VPagination v-model="page" class="mp-pagination" :length="pages" :total-visible="smAndDown ? 3 : 7" show-first-last-page @update:model-value="load" />
        </footer>
    </template>
    <div v-else-if="tab==='cache'">
      <p class="music-cache-summary mb-4" role="status" aria-label="MusicBrainz 缓存统计">识别结果 {{ items.length }} 条 · 资料请求缓存 {{ requestCacheCount }} 条</p>
      <p v-if="!items.length && requestCacheCount" class="music-cache-summary mb-4">按名称或 ID 搜索、读取的资料会缓存；下表仅展示自动识别结果。清空后再次读取需要重新请求 MusicBrainz。</p>
      <MusicRecognitionCachePanel v-model:selected-items="selectedCache" :items="items.filter(item=>[item.title,item.album,(item.artists||[]).join(' '),item.key].join(' ').toLowerCase().includes((query||'').toLowerCase()))" :loading="loading" @delete="clearCache" />
    </div>
    <template v-else><VProgressLinear v-if="loading" indeterminate color="primary" /><VRow class="mt-2"><VCol v-for="item in items" :key="`${item.media_source}:${item.music_type}:${item.media_id}`" cols="12" md="6" lg="4"><MusicCard :music="item" @open="openDetail" @artist="openDetail" @album="openDetail" /></VCol></VRow><div v-if="!loading && !items.length" class="text-center pa-8 text-medium-emphasis">暂无音乐结果</div><div v-if="tab === 'explore'" class="music-pagination"><VBtn variant="text" :disabled="page <= 1 || loading" @click="page--; load()">上一页</VBtn><span>{{ page }}</span><VBtn variant="text" :disabled="!exploreMore || loading" @click="page++; load()">下一页</VBtn></div></template>

    <VDialog v-model="detailOpen" max-width="76rem" :fullscreen="smAndDown" scrollable><VCard><VCardItem title="音乐详情" class="pe-16" /><DialogCloseBtn @click="detailOpen = false; detailRequest++" /><VDivider /><VCardText><VProgressLinear v-if="detailBusy" indeterminate /><VAlert v-if="detailError" type="error" variant="tonal">{{ detailError }}</VAlert><MusicDetailLayout v-if="detail" :title="detail.title || detail.name" :cover="detail.cover_url || detail.image_url" :rounded="detailKind === 'artist'" :attributes="[sourceLabel(detail.media_source),detail.release_date,detail.audio_specs,formatMusicDuration(detail.duration)].filter(Boolean)"><template #subtitle><span v-if="detailKind==='artist'">{{ detail.disambiguation || detail.sort_name }}</span><VBtn v-for="(artist,index) in detail.artists || []" :key="index" variant="text" :disabled="!detail.artist_ids?.[index]" @click="openDetail({media_source:detail.media_source,media_id:detail.artist_ids[index],music_type:'artist'})">{{ artist }}</VBtn></template><template #body><p v-if="detail.overview" class="music-overview-text">{{ detail.overview }}</p><VBtn v-if="/^https?:\/\//i.test(detail.detail_link || '')" :href="detail.detail_link" target="_blank" rel="noopener noreferrer" variant="text" prepend-icon="mdi-link">{{ sourceLabel(detail.media_source) }}</VBtn><VSelect v-if="editions.length" :model-value="release" :items="editions.map(item=>({value:item.media_id,title:[item.title,item.date,item.country,(item.formats||[]).join('/')].filter(Boolean).join(' · ')}))" label="发行版本" :disabled="detailBusy" @update:model-value="openDetail(detail,$event)" /><template v-if="detailAlbum"><VBtn variant="text" color="primary" prepend-icon="mdi-album" @click="openDetail({...detailAlbum,music_type:'album'})">{{ detailAlbum.title }}</VBtn><MusicTrackList :tracks="detailAlbum.tracks || []" :active-media-id="detail.media_id" @open="openDetail" /></template><MusicTrackList v-if="detail.tracks?.length" :tracks="detail.tracks" @open="openDetail" /></template><template #facts><div v-for="[label,value] in detailFacts" :key="label" class="music-detail-fact"><span>{{ label }}</span><span>{{ value }}</span></div><div v-if="detail.genres?.length"><strong>流派</strong><p>{{ detail.genres.join(' / ') }}</p></div><div v-if="detail.tags?.length"><strong>标签</strong><p>{{ detail.tags.join(' / ') }}</p></div><div v-for="field in ['composers','conductors','orchestras']" :key="field"><template v-if="detail[field]?.length"><strong>{{ {composers:'作曲',conductors:'指挥',orchestras:'乐团'}[field] }}</strong><p>{{ detail[field].join(' / ') }}</p></template></div></template><template v-if="detailKind==='artist'"><h3 class="text-h6 mt-4">艺术家作品</h3><VTabs v-model="artistType" color="primary" show-arrows @update:model-value="loadArtistAlbums(true)"><VTab value="album">专辑</VTab><VTab value="ep">EP</VTab><VTab value="single">单曲</VTab><VTab value="compilation">合辑</VTab><VTab value="soundtrack">原声</VTab><VTab value="live">现场</VTab><VTab value="remix">混音</VTab></VTabs><VProgressLinear v-if="relatedBusy" indeterminate /></template><h3 v-else-if="related.length" class="text-h6 mt-4">{{ relatedLabel }}</h3><VRow class="mt-4"><VCol v-for="item in related" :key="item.media_id" cols="12" md="6"><MusicCard :music="item" @open="openDetail" @artist="openDetail" @album="openDetail" /></VCol></VRow><div v-if="detailKind==='artist'" class="music-pagination"><VBtn :disabled="relatedPage<=1 || relatedBusy" variant="text" @click="relatedPage--; loadArtistAlbums()">上一页</VBtn><span>{{ relatedPage }}</span><VBtn :disabled="related.length<30 || relatedBusy" variant="text" @click="relatedPage++; loadArtistAlbums()">下一页</VBtn></div><template v-if="relatedArtists.length"><h3 class="text-h6 mt-4">相关艺术家</h3><div class="music-related-artists"><MusicArtistCard v-for="item in relatedArtists" :key="item.media_id" :artist="item" @open="openDetail" /></div></template></MusicDetailLayout></VCardText></VCard></VDialog>

    <MusicSongPreview v-if="songPreview" :key="songPreview.path" :item="songPreview" @close="songPreview=null" @edit="openEditor" />
    <MusicCorrectionDialog v-if="correctionGroup" :group="correctionGroup" :busy="busy" @close="correctionGroup = null" @apply="correctGroup" />
    <MusicTagEditor v-if="editorOpen" :key="editor?.path || 'loading'" :visible="!previewOpen" :item="editor" :focus-field="editorFocus" :error="editorError || taskError" :busy="busy" @close="editorOpen=false; editorRequest++" @save="saveEditor" />

    <VDialog :model-value="actionOpen && !selectorOpen" @update:model-value="actionOpen = $event" max-width="42rem" :fullscreen="smAndDown" scrollable>
      <VCard><VCardItem :title="actionLabel" :subtitle="`共 ${actionPaths.length} 项`" class="pe-16" /><DialogCloseBtn @click="actionOpen = false" /><VDivider />
        <VCardText><VAlert v-if="taskError" type="error" variant="tonal" class="mb-3">{{ taskError }}</VAlert>
          <p class="mb-4">按音乐刮削设置更新所选文件的标签、封面和歌词，保留当前文件名和位置。</p>
          <VSelect v-model="musicType" class="mb-4" label="音乐实体" prepend-inner-icon="mdi-music-box-multiple" :items="[{title:'单曲',value:'recording'},{title:'专辑',value:'album'},{title:'艺术家合集',value:'artist_collection',props:{disabled:!collectionRoot}}]" />
          <VAlert v-if="musicType==='artist_collection'" type="info" variant="tonal" class="mb-4">按专辑目录分别识别；根目录和单曲目录中的歌曲按单曲识别。</VAlert>
          <template v-else>
            <VTextField class="mb-4" :model-value="selection ? `${sourceLabel(selection.media_source)} · ${selection.media_id}` : ''" label="指定音乐或专辑" placeholder="留空自动识别" readonly clearable @click:clear="selection = null"><template #append-inner><VBtn icon="mdi-magnify" variant="text" aria-label="选择音乐资料" @click="selectorOpen = true" /></template></VTextField>
            <MusicReleaseSelect v-if="selection?.media_source === 'musicbrainz' && selection?.music_type === 'album'" v-model="selection.musicbrainz_release_id" :album-id="selection.media_id" :disabled="busy" @loading="releaseLoading=$event" @error="releaseLoadError=$event" />
          </template>
          <MusicProcessingOptions v-model:cue-enable="cueEnable" v-model:track-match="trackMatch" :entity="musicType" :disabled="busy" />
        </VCardText><VDivider /><VCardActions class="app-dialog-actions"><VSpacer /><VBtn color="default" variant="text" @click="actionOpen = false">取消</VBtn><VBtn color="primary" variant="flat" :disabled="busy || releaseLoading || !actionPaths.length || !!selectedReleaseError" @click="previewAction">预览</VBtn></VCardActions>
      </VCard>
    </VDialog>

    <VDialog v-model="selectorOpen" max-width="700" :fullscreen="smAndDown" scrollable><VCard><VCardText><VSelect v-model="selectorSource" :items="musicSources" label="音乐数据源" /><MusicIdSelector :key="selectorSource" :type="selectorSource" :music-types="[musicType]" @select="chooseMusic" @close="selectorOpen = false" /></VCardText></VCard></VDialog>

    <VDialog :model-value="previewOpen && !correctionGroup" @update:model-value="previewOpen = $event" max-width="64rem" :fullscreen="smAndDown" scrollable><VCard><VCardItem :title="preview?.operation === 'edit' ? '音乐修改预览' : '音乐刮削预览'" :subtitle="`共 ${preview?.items?.length || 0} 项`" class="pe-16" /><DialogCloseBtn @click="previewOpen = false" /><VDivider /><VCardText><VAlert v-if="taskError" type="error" variant="tonal" class="mb-3">{{ taskError }}</VAlert><MusicPreview :groups="previewGroups" :disabled="busy || preview?.operation === 'edit'" :scope-complete="true" :corrected="Object.keys(corrections).length > 0" @correct="correctionGroup = $event" /></VCardText><VDivider /><VCardActions class="app-dialog-actions"><VSpacer /><VBtn color="default" variant="text" @click="previewOpen = false">{{ editorOpen ? '返回编辑' : '取消' }}</VBtn><VBtn color="primary" variant="flat" :disabled="!canExecute" @click="submit('execute', {preview_task_id: previewTask})">{{ preview?.operation === 'edit' ? '保存修改' : '确认' }}</VBtn></VCardActions></VCard></VDialog>
    <VDialog v-model="resultOpen" max-width="48rem" scrollable><VCard><VCardItem title="音乐任务结果" class="pe-16" /><DialogCloseBtn @click="resultOpen=false" /><VCardText><VAlert v-for="warning in resultData?.warning_details || []" :key="warning" type="warning" variant="tonal" class="mb-3">{{ warning }}</VAlert><VList><VListItem v-for="item in resultData?.items || []" :key="item.path" :title="item.path" :subtitle="item.message || '已扫描'"><template #prepend><VIcon :icon="item.success===false ? 'mdi-alert-circle-outline' : 'mdi-check-circle-outline'" :color="item.success===false ? 'error' : 'success'" /></template></VListItem></VList></VCardText><VCardActions class="app-dialog-actions"><VSpacer /><VBtn variant="text" @click="viewLogs">查看日志</VBtn><VBtn variant="flat" @click="resultOpen=false">关闭</VBtn></VCardActions></VCard></VDialog>
    <VDialog v-model="cacheConfirm" max-width="28rem"><VCard title="确认清空音乐识别缓存？"><VCardText>将清空 MusicBrainz 识别结果 {{ items.length }} 条及资料请求缓存 {{ requestCacheCount }} 条，本地音乐文件保持不变。</VCardText><VCardActions class="app-dialog-actions"><VSpacer /><VBtn color="default" variant="text" @click="cacheConfirm = false">取消</VBtn><VBtn color="error" variant="flat" :loading="cacheBusy" @click="clearCache()">清空</VBtn></VCardActions></VCard></VDialog>
  </div>
</template>

<style scoped>
.music-cache-summary{color:var(--mp-muted-fg);overflow-wrap:anywhere;}
/* MP c630c799: 艺人卡片沿用海报网格的 144/104px 最小宽度。 */
.music-related-artists{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,144px),1fr));gap:16px;}
@media(max-width:599.98px){.music-related-artists{grid-template-columns:repeat(auto-fill,minmax(min(100%,104px),1fr));gap:8px;}}

.music-workbench{display:grid;grid-template-columns:minmax(15rem,19rem) minmax(0,1fr);gap:1.25rem;align-items:start;}.music-workbench-files{min-inline-size:0;}.streaming-chart-chips{min-inline-size:0;}
@media(max-width:960px){.music-workbench{grid-template-columns:minmax(0,1fr);}}

.music-page-shell--library{display:flex;flex-direction:column;min-block-size:0;overflow:hidden;}
.music-page-shell--library>*{flex-shrink:0;}
.music-page-shell--library>.v-alert{flex:0 0 auto;min-inline-size:0;overflow-wrap:anywhere;}
.music-page-shell--library .music-workbench{flex:1 1 auto;min-block-size:0;overflow:auto;overscroll-behavior:contain;}
.music-library-footer{display:flex;flex-wrap:wrap;align-items:center;gap:12px;padding-block-start:12px;}.music-library-footer :deep(.v-pagination){max-inline-size:100%;margin-inline-start:auto;}
.music-page-size{flex:0 0 100px;}.music-pagination-info{font-size:.8rem;}
.music-page-size :deep(.v-field){border:0!important;border-radius:var(--app-vuetify-rounded-pill);background:rgba(var(--v-theme-surface-variant),.04)!important;box-shadow:none!important;min-block-size:42px;}
.music-page-size :deep(.v-field__outline),.music-page-size :deep(.v-field__overlay){display:none;}
.music-library-footer :deep(:is(.v-pagination__item,.v-pagination__first,.v-pagination__prev,.v-pagination__next,.v-pagination__last)){margin-block:0;}
@media(max-width:540px){.music-library-footer :deep(.v-pagination){inline-size:100%;}.music-library-footer :deep(.v-pagination__list){justify-content:flex-end;}}
.music-page-shell { min-inline-size: 0; }
.music-toolbar,.music-selection,.music-pagination,.music-preview-header { display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
.music-toolbar > .v-input { flex:1 1 220px; min-inline-size:0; }
.music-toolbar .music-sources { max-inline-size:340px; }.music-toolbar .music-kind { max-inline-size:200px; }
.music-selection { padding-block:12px; }.music-selection > .v-input { flex:0 0 auto; }
.music-library-identity { display:flex; align-items:center; gap:12px; padding-block:12px; min-inline-size:240px; }
.music-library-identity > div:last-child { min-inline-size:0; }.music-title-link { text-align:start; overflow-wrap:anywhere; font-weight:600; }
.music-path { overflow-wrap:anywhere; }.music-pagination { justify-content:center; padding-block:16px; }.music-pagination > .v-input { max-inline-size:110px; }
.music-detail-fact {display:flex;justify-content:space-between;gap:16px;padding-block:8px;border-bottom:1px solid rgba(var(--v-theme-on-surface),.12);overflow-wrap:anywhere;}.music-detail-fact>span:last-child{text-align:end;min-width:0;}
.music-overview-text { white-space:pre-wrap; overflow-wrap:anywhere; margin-block-end:20px; }
.music-preview-group { margin-block-end:12px; border:1px solid rgba(var(--v-border-color),var(--v-border-opacity)); border-radius:10px; overflow-wrap:anywhere; }
.music-preview-header { padding:12px; }.music-preview-paths { display:grid; grid-template-columns:1fr 1fr; gap:12px; padding:12px; border-top:1px solid rgba(var(--v-border-color),var(--v-border-opacity)); }.music-preview-paths > div { min-inline-size:0; }
@media(max-width:600px){.music-preview-paths{grid-template-columns:1fr;}.music-toolbar .music-sources,.music-toolbar .music-kind{max-inline-size:none;}.music-library :deep(.v-table__wrapper){overflow-x:auto;}}
</style>
