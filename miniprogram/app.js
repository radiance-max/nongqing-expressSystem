// app.js
App({
  globalData: {
    // ═══════════════════════════════════════════════════════════════
    //  ⚠️ 修改为你的 Flask 服务器地址
    //
    //  开发时（手机 + 电脑同一 WiFi）：
    //    1. 命令行输入 ipconfig 查看你的局域网 IP（如 192.168.1.105）
    //    2. 替换下面的地址
    //    3. 在微信开发者工具中勾选「不校验合法域名」
    //
    //  生产时：替换为你的公网服务器地址
    // ═══════════════════════════════════════════════════════════════
    API_BASE: 'http://127.0.0.1:5000',
    city: '兰州',
    userInfo: null
  },

  onLaunch() {
    // 获取系统信息
    const sys = wx.getSystemInfoSync();
    this.globalData.systemInfo = sys;
    this.globalData.isPC = sys.platform === 'mac' || sys.platform === 'windows';
    console.log('📱 农讯智绘小程序启动', sys.platform);
  },

  // 获取当前城市
  getCity() {
    return this.globalData.city;
  },

  // 设置城市
  setCity(city) {
    this.globalData.city = city;
  }
});
