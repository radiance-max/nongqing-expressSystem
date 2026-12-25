const api = require('../../utils/api');
const app = getApp();

const TYPE_LABELS = {
  weather: '天气',
  warning: '预警',
  policy: '政策',
  tech: '指导'
};

Page({
  data: {
    city: '兰州',
    posterType: 'weather',
    typeLabel: '天气',
    generating: false,
    posterUrl: '',
    loadError: false,
    errorMsg: '',
    history: []
  },

  onLoad() {
    this.setData({ city: app.getCity() || '兰州' });
  },

  onShow() {
    const newCity = app.getCity();
    if (newCity && newCity !== this.data.city) {
      this.setData({ city: newCity, posterUrl: '', loadError: false, errorMsg: '' });
    }
  },

  selectType(e) {
    const type = e.currentTarget.dataset.type;
    this.setData({
      posterType: type,
      typeLabel: TYPE_LABELS[type] || '天气',
      posterUrl: '',
      loadError: false,
      errorMsg: ''
    });
  },

  async generatePoster() {
    if (this.data.generating) return;
    this.setData({ generating: true, posterUrl: '', loadError: false, errorMsg: '' });

    try {
      const res = await api.generatePoster(this.data.city, this.data.posterType);
      if (res.code === 200 && res.data && res.data.poster_url) {
        const baseUrl = app.globalData.API_BASE;
        let posterPath = res.data.poster_url;
        // 确保 URL 路径用正斜杠
        posterPath = posterPath.replace(/\\/g, '/');
        const fullUrl = baseUrl + posterPath + '?t=' + Date.now();

        this.setData({
          posterUrl: fullUrl,
          generating: false
        });

        // 加入历史
        const history = this.data.history;
        history.unshift(fullUrl);
        if (history.length > 10) history.pop();
        this.setData({ history });
      } else {
        const errMsg = res.msg || '生成失败，请先抓取数据';
        wx.showModal({
          title: '生成失败',
          content: errMsg + '\n\n💡 提示：点击首页「刷新数据」按钮，再重新生成',
          showCancel: true,
          cancelText: '知道了',
          confirmText: '去首页刷新',
          success: (r) => {
            if (r.confirm) {
              wx.switchTab({ url: '/pages/index/index' });
            }
          }
        });
        this.setData({ generating: false, errorMsg: errMsg });
      }
    } catch(e) {
      let errMsg = '网络错误';
      if (e.errno === 'ERR_CONNECT_FAILED' || (e.errMsg && e.errMsg.indexOf('timeout') > -1)) {
        errMsg = '连接超时，请检查服务器是否运行';
      } else if (e.errMsg && e.errMsg.indexOf('not in domain list') > -1) {
        errMsg = '域名未配置，请确认「不校验合法域名」已勾选';
      }
      wx.showModal({
        title: '请求失败',
        content: errMsg + '\n\n' + (e.errMsg || ''),
        showCancel: false
      });
      this.setData({ generating: false, errorMsg: errMsg });
    }
  },

  onImageError() {
    this.setData({ loadError: true });
    wx.showToast({ title: '图片加载失败，请检查网络', icon: 'none' });
  },

  previewFull() {
    if (this.data.posterUrl) {
      wx.previewImage({
        urls: [this.data.posterUrl],
        current: this.data.posterUrl
      });
    }
  },

  previewImage(e) {
    const url = e.currentTarget.dataset.url;
    wx.previewImage({
      urls: [url],
      current: url
    });
  },

  savePoster() {
    const url = this.data.posterUrl;
    if (!url) return;
    wx.showLoading({ title: '保存中...' });
    wx.downloadFile({
      url: url,
      success(res) {
        if (res.statusCode === 200) {
          wx.saveImageToPhotosAlbum({
            filePath: res.tempFilePath,
            success() {
              wx.hideLoading();
              wx.showToast({ title: '已保存到相册', icon: 'success' });
            },
            fail(err) {
              wx.hideLoading();
              console.error('保存到相册失败', err);
              wx.showModal({
                title: '保存失败',
                content: '需要相册权限才能保存，请前往设置打开',
                showCancel: true,
                confirmText: '去设置',
                success(r) {
                  if (r.confirm) {
                    wx.openSetting();
                  }
                }
              });
            }
          });
        } else {
          wx.hideLoading();
          wx.showToast({ title: '下载失败(' + res.statusCode + ')', icon: 'none' });
        }
      },
      fail(err) {
        wx.hideLoading();
        console.error('下载失败', err);
        wx.showModal({
          title: '下载失败',
          content: '请确保服务器可访问，或使用「查看大图」后手动截图保存',
          showCancel: false
        });
      }
    });
  }
});
