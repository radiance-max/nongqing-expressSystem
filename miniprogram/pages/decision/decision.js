const api = require('../../utils/api');
const app = getApp();

Page({
  data: {
    city: '兰州',
    loading: true,
    factors: { weather: '--', weatherRisk: '--', weatherRiskLevel: '低', pestRisk: '--', pestRiskLevel: '低', funding: '--', subsidy: '--' },
    plans: [],
    recommendation: null
  },

  onLoad() {
    this.setData({ city: app.getCity() || '兰州' });
    this.loadDecision();
  },

  onShow() {
    const newCity = app.getCity();
    if (newCity && newCity !== this.data.city) {
      this.setData({ city: newCity, loading: true });
      this.loadDecision();
    }
  },

  async loadDecision() {
    const city = this.data.city;
    try {
      const res = await api.getDecisionPlan(city);
      if (res.code !== 200 || !res.data) {
        this.setData({ loading: false });
        return;
      }
      const d = res.data;

      // 因子
      let factors = { weather: '--', weatherRisk: '--', weatherRiskLevel: '低', pestRisk: '--', pestRiskLevel: '低', funding: '--', subsidy: '--' };
      if (d.factors) {
        const f = d.factors;
        factors = {
          weather: (f.current_temperature || '') + ' ' + (f.current_weather || ''),
          weatherRisk: (f.weather_risk && f.weather_risk.level) || '--',
          weatherRiskLevel: (f.weather_risk && f.weather_risk.level === '高' ? 'gao' : f.weather_risk && f.weather_risk.level === '中' ? 'zhong' : 'di'),
          pestRisk: (f.pest_risk && f.pest_risk.level) || '--',
          pestRiskLevel: (f.pest_risk && f.pest_risk.level === '高' ? 'gao' : f.pest_risk && f.pest_risk.level === '中' ? 'zhong' : 'di'),
          funding: (f.funding_baseline && f.funding_baseline.per_mu) || '--',
          subsidy: (f.policy && f.policy.subsidy) || '--'
        };
      }

      // 方案
      const plans = (d.plans || []).map(p => {
        const isRec = d.comparison && d.comparison.recommendation && d.comparison.recommendation.plan_id === p.id;
        const riskOverall = (p.risk_assessment && p.risk_assessment.overall) || '--';
        const riskColor = riskOverall === '高' ? '#e74c3c' : riskOverall === '中' ? '#e67e22' : '#27ae60';
        return {
          id: p.id,
          name: p.name,
          strategy: p.strategy || '',
          cost: (p.cost_estimate && p.cost_estimate.total) || '--',
          yield: (p.expected_benefit && p.expected_benefit.yield_rate) || '--',
          risk: riskOverall,
          riskColor,
          recommended: isRec,
          pros: p.pros || [],
          cons: p.cons || []
        };
      });

      this.setData({
        factors,
        plans,
        recommendation: (d.comparison && d.comparison.recommendation) || null,
        loading: false
      });
    } catch(e) {
      console.error('决策加载失败', e);
      wx.showToast({ title: '决策生成失败', icon: 'none' });
      this.setData({ loading: false });
    }
  },

  refreshDecision() {
    this.setData({ loading: true });
    this.loadDecision();
  }
});
