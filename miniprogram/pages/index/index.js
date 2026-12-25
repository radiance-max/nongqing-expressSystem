const api = require('../../utils/api');
const app = getApp();

// 天气→渐变 & 图标映射
const WEATHER_MAP = {
  '晴': { icon: '☀️', gradient: ['#f39c12', '#e67e22'] },
  '多云': { icon: '⛅', gradient: ['#5dade2', '#2e86c1'] },
  '阴': { icon: '☁️', gradient: ['#7f8c8d', '#5d6d7e'] },
  '小雨': { icon: '🌦️', gradient: ['#5dade2', '#2e86c1'] },
  '中雨': { icon: '🌧️', gradient: ['#3498db', '#1a5276'] },
  '大雨': { icon: '🌧️', gradient: ['#2e86c1', '#154360'] },
  '暴雨': { icon: '🌊', gradient: ['#1a5276', '#0e2f4a'] },
  '雷阵雨': { icon: '⛈️', gradient: ['#7d3c98', '#4a235a'] },
  '雪': { icon: '❄️', gradient: ['#aed6f1', '#85c1e9'] },
  '小雪': { icon: '🌨️', gradient: ['#d4e6f1', '#a9cce3'] },
  '雾': { icon: '🌫️', gradient: ['#bdc3c7', '#95a5a6'] },
};

Page({
  data: {
    city: '兰州',
    currentTime: '',
    loading: true,
    // 天气英雄区
    whTemp: '--', whWeather: '--', whIcon: '🌤️',
    whHigh: '--', whLow: '--',
    whGradientStart: '#5dade2', whGradientEnd: '#2e86c1',
    // 统计卡片
    weather: { temp: '--', weather: '--', updateTime: '--' },
    warning: { hasWarning: false, label: '✅ 无预警', subLabel: '当前安全', level: '', levelColor: '#95a5a6' },
    policy: { count: 0, updateTime: '--' },
    guide: { label: '--', subLabel: '请先抓取数据' },
    trendData: [],
    dataSources: [],
    solarTerm: null
  },

  onLoad() {
    this.setData({ city: app.getCity() || '兰州' });
    this.loadData();
    this.startClock();
    // 每5分钟自动刷新天气数据
    this._refreshTimer = setInterval(() => {
      const city = app.getCity() || this.data.city;
      this.loadData();
    }, 5 * 60 * 1000);
  },

  onShow() {
    const newCity = app.getCity();
    if (newCity && newCity !== this.data.city) {
      this.setData({ city: newCity, loading: true });
      this.loadData();
    } else if (newCity) {
      // 每次切回首页，如果数据超过2分钟，静默刷新
      this._refreshIfStale();
    }
  },

  onUnload() {
    // 清除定时器，防止内存泄漏
    if (this._refreshTimer) {
      clearInterval(this._refreshTimer);
      this._refreshTimer = null;
    }
  },

  /**
   * 页面相关事件处理函数--监听用户下拉动作
   */
  onPullDownRefresh() {
    this.loadData().then(() => {
      wx.stopPullDownRefresh();
    }).catch(() => {
      wx.stopPullDownRefresh();
    });
  },

  // 超过2分钟则静默刷新
  _refreshIfStale() {
    if (!this._lastRefreshTime) return;
    const elapsed = Date.now() - this._lastRefreshTime;
    if (elapsed > 2 * 60 * 1000) {
      this.loadData();
    }
  },

  async loadData() {
    const city = this.data.city;
    try {
      const [overviewRes, trendRes, solarRes] = await Promise.all([
        api.getOverview(city),
        api.getWeatherTrend(city),
        api.getSolarTerm()
      ]);

      // ===== 天气英雄区（优先用实时API） =====
      let whTemp = '--', whWeather = '--', whIcon = '🌤️', whHigh = '--', whLow = '--';
      let gradStart = '#5dade2', gradEnd = '#2e86c1';

      try {
        const live = await api.getWeather7day(city);
        if (live.code === 200 && live.data) {
          const d = live.data;
          whTemp = (d.current_temp || '').replace('℃', '') || '--';
          whWeather = d.current_weather || '--';
          whHigh = d.highs ? d.highs[0] : '--';
          whLow = d.lows ? d.lows[0] : '--';
          const wm = WEATHER_MAP[whWeather] || WEATHER_MAP['多云'];
          whIcon = wm.icon;
          gradStart = wm.gradient[0];
          gradEnd = wm.gradient[1];
        }
      } catch (e) { /* 实时API不可用，走缓存 */ }

      // ===== 统计卡片数据 =====
      let weather = { temp: '--', weather: '--', updateTime: '--' };
      let warning = { hasWarning: false, label: '✅ 无预警', subLabel: '当前安全', level: '', levelColor: '#95a5a6', type: '', desc: '' };
      let policy = { count: 0, updateTime: '--' };
      let guide = { label: '--', subLabel: '请先抓取数据' };

      if (overviewRes.data) {
        const od = overviewRes.data;

        if (od.weather) {
          weather = {
            temp: od.weather.temperature || '--',
            weather: od.weather.weather || '--',
            updateTime: (od.weather.update_time || '--').slice(0, 16)
          };
          // 如果英雄区没有实时数据，用缓存填充
          if (whTemp === '--') {
            whTemp = (od.weather.temperature || '--').replace('℃', '');
            whWeather = od.weather.weather || '--';
            const wm = WEATHER_MAP[whWeather] || WEATHER_MAP['多云'];
            whIcon = wm.icon;
            gradStart = wm.gradient[0];
            gradEnd = wm.gradient[1];
          }
        }

        try {
          const warnRes = await api.getWarningStats(city);
          if (warnRes.code === 200 && warnRes.data && warnRes.data.has_warning) {
            const w = warnRes.data;
            warning = {
              hasWarning: true, label: w.warning_type || '预警',
              subLabel: (w.defense_guide || '').slice(0, 30),
              type: w.warning_type, desc: (w.defense_guide || '').slice(0, 50),
              level: w.warning_level, levelColor: w.level_color || '#e74c3c'
            };
          }
        } catch(e) {}

        if (od.policy) {
          policy = {
            count: od.policy.count || 0,
            updateTime: (od.policy.latest && od.policy.latest.publish_time) || '--'
          };
        }

        if (od.guide) {
          const g = od.guide;
          guide = {
            label: (g.temperature || '') + ' ' + (g.weather || ''),
            subLabel: '🌾' + (g.plant_guide || []).length + '条 · 🐮' + (g.breed_guide || []).length + '条'
          };
        }
      }

      // ===== 趋势数据 =====
      let trendData = [];
      if (trendRes.code === 200 && trendRes.data && trendRes.data.dates) {
        const d = trendRes.data;
        const dates = d.dates || [];
        const highs = d.highs || [];
        const lows = d.lows || [];
        const weathers = d.weathers || [];
        const maxHigh = Math.max(...highs, 40);
        const minLow = Math.min(...lows, 0);
        const range = maxHigh - minLow || 1;
        trendData = dates.map((date, i) => {
          const h = highs[i] || 0, l = lows[i] || 0;
          const barLeft = ((l - minLow) / range) * 100;
          const barWidth = ((h - l) / range) * 100;
          return {
            date: date.slice(-5), weather: weathers[i] || '?',
            high: h, low: l,
            barLeft: Math.max(0, barLeft), barWidth: Math.max(4, barWidth)
          };
        });
      }

      // ===== 数据源 =====
      let dataSources = [];
      if (overviewRes.data && overviewRes.data.data_status) {
        const map = { weather: { icon: '🌤️', name: '心知天气' }, warning: { icon: '⚠️', name: '高德预警' }, policy: { icon: '📄', name: '政策数据' }, guide: { icon: '🌾', name: '农事指导' } };
        dataSources = Object.entries(map).map(([k, v]) => {
          const st = overviewRes.data.data_status[k] || {};
          return { ...v, status: st.status && st.status.includes('✅'), statusText: st.status || '等待获取' };
        });
      }

      // ===== 节气 =====
      let solarTerm = null;
      if (solarRes.code === 200 && solarRes.data && solarRes.data.current) {
        solarTerm = solarRes.data.current;
      }

      this.setData({
        whTemp, whWeather, whIcon, whHigh, whLow,
        whGradientStart: gradStart, whGradientEnd: gradEnd,
        weather, warning, policy, guide, trendData, dataSources,
        solarTerm, loading: false
      });
      // 记录刷新时间戳
      this._lastRefreshTime = Date.now();
    } catch (e) {
      console.error('首页加载失败', e);
      wx.showToast({ title: '数据加载失败，请检查网络', icon: 'none' });
      this.setData({ loading: false });
    }
  },

  startClock() {
    const update = () => {
      const n = new Date();
      const s = n.getFullYear()+'-'+String(n.getMonth()+1).padStart(2,'0')+'-'+String(n.getDate()).padStart(2,'0')+' '+String(n.getHours()).padStart(2,'0')+':'+String(n.getMinutes()).padStart(2,'0');
      this.setData({ currentTime: s });
    };
    update();
    setInterval(update, 30000);
  },

  showCityPicker() {
    const cities = ['兰州', '北京', '上海', '广州', '长沙', '成都', '哈尔滨', '乌鲁木齐', '武汉', '杭州', '南京', '重庆', '西安', '郑州', '济南', '沈阳'];
    wx.showActionSheet({
      itemList: cities,
      success: (res) => {
        const city = cities[res.tapIndex];
        if (city) { app.setCity(city); this.setData({ city, loading: true }); this.loadData(); }
      }
    });
  },

  showSolarTip() {
    if (this.data.solarTerm) {
      const s = this.data.solarTerm;
      wx.showModal({ title: '🌿 ' + s.name, content: (s.advice || '') + '\n\n' + (s.tips || []).join('\n'), showCancel: false });
    }
  },

  goWeather() { wx.switchTab({ url: '/pages/weather/weather' }); },
  goDecision() { wx.switchTab({ url: '/pages/decision/decision' }); },
  goPoster() { wx.switchTab({ url: '/pages/poster/poster' }); },

  async refreshData() {
    wx.showLoading({ title: '刷新中...' });
    try {
      await api.crawlData(this.data.city);
      wx.hideLoading();
      wx.showToast({ title: '数据已刷新', icon: 'success' });
      this.loadData();
    } catch(e) {
      wx.hideLoading();
      wx.showToast({ title: '刷新失败', icon: 'none' });
    }
  }
});
