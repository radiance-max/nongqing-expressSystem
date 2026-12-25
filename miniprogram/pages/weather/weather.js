const api = require('../../utils/api');
const app = getApp();

const WEATHER_ICONS = {
  '晴': '☀️', '多云': '⛅', '阴': '☁️',
  '小雨': '🌦️', '中雨': '🌧️', '大雨': '🌧️', '暴雨': '🌊',
  '雷阵雨': '⛈️', '雪': '❄️', '小雪': '🌨️', '中雪': '🌨️', '大雪': '❄️',
  '雾': '🌫️', '冻雨': '🌧️', '阵雨': '🌦️', '阵雪': '🌨️',
};

const WEATHER_GRADIENTS = {
  '晴': ['#f39c12', '#e67e22'],
  '多云': ['#5dade2', '#2e86c1'],
  '阴': ['#7f8c8d', '#5d6d7e'],
  '小雨': ['#5dade2', '#2e86c1'],
  '中雨': ['#3498db', '#1a5276'],
  '大雨': ['#2e86c1', '#154360'],
  '暴雨': ['#1a5276', '#0e2f4a'],
  '雷阵雨': ['#7d3c98', '#4a235a'],
  '雪': ['#aed6f1', '#85c1e9'],
  '小雪': ['#d4e6f1', '#a9cce3'],
  '雾': ['#bdc3c7', '#95a5a6'],
};

const WEEK_DAYS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];

Page({
  data: {
    city: '兰州',
    loading: true,
    currentTemp: '--',
    currentWeather: '晴',
    weatherIcon: '☀️',
    updateTime: '--',
    gradientStart: '#5dade2',
    gradientEnd: '#2e86c1',
    forecast: [],
    todayHigh: '--', todayLow: '--',
    todayPrecip: 0, windSpeed: '',
    dataSource: '--',
    agriTip: ''
  },

  onLoad() {
    this.setData({ city: app.getCity() || '兰州' });
    this.loadWeather();
    // 每5分钟自动刷新天气
    this._refreshTimer = setInterval(() => {
      this.loadWeather();
    }, 5 * 60 * 1000);
  },

  onShow() {
    const newCity = app.getCity();
    if (newCity && newCity !== this.data.city) {
      this.setData({ city: newCity, loading: true });
      this.loadWeather();
    } else if (newCity) {
      this._refreshIfStale();
    }
  },

  onUnload() {
    if (this._refreshTimer) {
      clearInterval(this._refreshTimer);
      this._refreshTimer = null;
    }
  },

  /**
   * 下拉刷新
   */
  onPullDownRefresh() {
    this.loadWeather().then(() => {
      wx.stopPullDownRefresh();
    }).catch(() => {
      wx.stopPullDownRefresh();
    });
  },

  _refreshIfStale() {
    if (!this._lastRefreshTime) return;
    if (Date.now() - this._lastRefreshTime > 2 * 60 * 1000) {
      this.loadWeather();
    }
  },

  async loadWeather() {
    const city = this.data.city;
    try {
      const res = await api.getWeather7day(city);
      if (res.code !== 200 || !res.data) {
        this.setData({ loading: false });
        return;
      }
      const d = res.data;
      const weather = d.current_weather || d.weathers[0] || '晴';
      const rawTemp = d.current_temp || (d.highs[0] + '℃');
      const temp = String(rawTemp).replace('℃', '') || '--';
      const icon = WEATHER_ICONS[weather] || '🌤️';
      const gradient = WEATHER_GRADIENTS[weather] || ['#5dade2', '#2e86c1'];

      const dates = d.dates || [];
      const highs = d.highs || [];
      const lows = d.lows || [];
      const weathers = d.weathers || [];
      const precips = d.precipitations || [];
      const maxHigh = Math.max(...highs, 40);
      const minLow = Math.min(...lows, 0);
      const range = maxHigh - minLow || 1;

      const today = dates[0] || '';
      const forecast = dates.map((dt, i) => {
        const dateObj = new Date(dt);
        const weekday = i === 0 ? '今天' : WEEK_DAYS[dateObj.getDay()];
        const w = weathers[i] || '?';
        const h = highs[i] || 0;
        const l = lows[i] || 0;
        return {
          date: dt.slice(5),
          weekday,
          weather: w,
          icon: WEATHER_ICONS[w] || '🌤️',
          high: h, low: l,
          precip: precips[i] || 0,
          isToday: i === 0,
          barLeft: Math.max(0, ((l - minLow) / range) * 100),
          barWidth: Math.max(4, ((h - l) / range) * 100)
        };
      });

      this.setData({
        currentTemp: temp,
        currentWeather: weather,
        weatherIcon: icon,
        updateTime: new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }),
        gradientStart: gradient[0],
        gradientEnd: gradient[1],
        forecast,
        todayHigh: highs[0] || '--',
        todayLow: lows[0] || '--',
        todayPrecip: precips[0] || 0,
        dataSource: 'Open-Meteo',
        loading: false
      });
      // 记录刷新时间戳
      this._lastRefreshTime = Date.now();

      // 农事建议
      try {
        const tipRes = await api.getAgriTips(city);
        if (tipRes.code === 200) {
          const t = tipRes.data;
          this.setData({
            agriTip: t.simple_tip || (
              t.weather_index ? ('温度指数: ' + (t.weather_index.温度指数||'--') + '，天气状况: ' + (t.weather_index.天气状况||'--')) : ''
            )
          });
        }
      } catch(e) {}

    } catch(e) {
      console.error('天气加载失败', e);
      wx.showToast({ title: '天气数据获取失败', icon: 'none' });
      this.setData({ loading: false });
    }
  }
});
