/**
 * 农讯智绘 · API 请求封装
 * 所有接口调用统一走这里
 */
const app = getApp();

/**
 * 通用请求
 */
function request(path, data = {}, method = 'GET') {
  return new Promise((resolve, reject) => {
    const baseUrl = app.globalData.API_BASE;
    wx.request({
      url: baseUrl + path,
      data: data,
      method: method,
      header: method === 'POST'
        ? { 'Content-Type': 'application/x-www-form-urlencoded' }
        : {},
      success(res) {
        if (res.statusCode === 200 && res.data && res.data.code === 200) {
          resolve(res.data);
        } else if (res.data) {
          resolve(res.data); // 让调用方处理非200 code
        } else {
          reject(new Error('请求失败: ' + res.statusCode));
        }
      },
      fail(err) {
        console.error('❌ API请求失败', path, err);
        reject(err);
      }
    });
  });
}

module.exports = {

  // ===== 天气 =====
  getWeather7day(city) {
    return request('/api/weather-7day', { city });
  },

  getWeatherTrend(city) {
    return request('/dashboard/weather-trend', { city });
  },

  // ===== 看板概览 =====
  getOverview(city) {
    return request('/dashboard/overview', { city });
  },

  // ===== 预警 =====
  getWarningStats(city) {
    return request('/dashboard/warning-stats', { city });
  },

  // ===== 决策 =====
  getDecisionPlan(city) {
    return request('/decision/plan', { city });
  },

  // ===== 政策 =====
  getPolicySummary() {
    return request('/dashboard/policy-summary');
  },

  // ===== 农事指导 =====
  getAgriTips(city) {
    return request('/dashboard/agri-tips', { city });
  },

  // ===== 海报生成 =====
  generatePoster(city, type) {
    return request('/generate/poster', { city, type }, 'POST');
  },

  // ===== 节气 =====
  getSolarTerm() {
    return request('/api/solar-term');
  },

  // ===== 抓取数据 =====
  crawlData(city) {
    return request('/crawl/data', { city }, 'POST');
  },

  // ===== 调度器状态 =====
  getSchedulerStatus() {
    return request('/api/scheduler/status');
  },

  // ===== 获取图片完整URL =====
  getImageUrl(relativePath) {
    const baseUrl = app.globalData.API_BASE;
    if (!relativePath) return '';
    if (relativePath.startsWith('http')) return relativePath;
    return baseUrl + relativePath;
  }
};
