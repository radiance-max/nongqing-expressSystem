from PIL import Image, ImageDraw, ImageFont
import os
import random

# ====================== 核心路径配置（兼容所有运行场景） ======================
CURRENT_FILE_PATH = os.path.abspath(__file__)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(CURRENT_FILE_PATH)))
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")
POSTER_DIR = os.path.join(BASE_DIR, "posters")
FONT_DIR = os.path.join(TEMPLATE_DIR, "fonts")

# 确保目录存在
for dir_path in [POSTER_DIR, FONT_DIR, os.path.join(TEMPLATE_DIR, "background_bg")]:
    os.makedirs(dir_path, exist_ok=True)

# ====================== 海报基础配置 ======================
POSTER_SIZE = (1080, 1920)  # 竖版1080x1920（适配手机）
BACKGROUND_MAIN_DIR = os.path.join(TEMPLATE_DIR, "background_bg")
BG_DISPLAY_Y = 800
BG_DISPLAY_HEIGHT = 1120  # 1920-800=1120（下半部分高度）


# ====================== 字体加载 ======================
def init_font(size):
    """初始化字体（兜底逻辑）"""
    msyh_path = "C:\\Windows\\Fonts\\msyh.ttc"
    try:
        if os.path.exists(msyh_path):
            return ImageFont.truetype(msyh_path, size)
    except Exception as e1:
        print(f"⚠️  加载微软雅黑失败：{e1}，尝试默认字体")

    try:
        default_font = ImageFont.load_default()
        return ImageFont.truetype(default_font.path, size)
    except Exception as e2:
        print(f"⚠️  加载默认字体失败：{e2}，使用极简字体")
        return ImageFont.load_default(size=size)


# 全局字体
FONT_LARGE = init_font(60)
FONT_MEDIUM = init_font(40)
FONT_SMALL = init_font(30)


# ====================== 背景图加载函数 ======================
def get_bg_image():
    """随机获取通用背景图，无则返回None（带日志调试）"""
    if not os.path.exists(BACKGROUND_MAIN_DIR):
        print(f"⚠️  通用背景目录不存在：{BACKGROUND_MAIN_DIR}")
        return None
    valid_ext = (".jpg", ".jpeg", ".png", ".bmp")
    all_bg = [f for f in os.listdir(BACKGROUND_MAIN_DIR) if f.lower().endswith(valid_ext)]
    if not all_bg:
        print(f"⚠️  通用背景目录无有效图片：{BACKGROUND_MAIN_DIR}")
        return None
    select_bg = random.choice(all_bg)
    bg_path = os.path.join(BACKGROUND_MAIN_DIR, select_bg)
    print(f"✅ 选中通用背景图：{select_bg}")
    return bg_path


# ====================== 核心海报类 ======================
class BasePoster:
    def __init__(self, lower_bg_path=None):
        self.lower_bg_path = lower_bg_path  # 子类传入的专属背景
        self.image = self._create_poster_canvas()  # 初始化画布
        self.draw = ImageDraw.Draw(self.image)  # 初始化绘图对象

    def _create_poster_canvas(self):
        """创建海报画布（核心：白色兜底+背景图叠加）"""
        # 1. 创建白色底画布
        canvas = Image.new("RGB", POSTER_SIZE, (255, 255, 255))

        # 2. 叠加通用背景图（全屏）
        bg_path = get_bg_image()
        if bg_path:
            try:
                bg_img = Image.open(bg_path).convert("RGB")
                # 缩放适配全屏（保持比例，高清晰度）
                bg_img = bg_img.resize(POSTER_SIZE,
                                       Image.Resampling.LANCZOS if hasattr(Image, 'Resampling') else Image.LANCZOS)
                canvas.paste(bg_img, (0, 0))
            except Exception as e:
                print(f"⚠️  加载通用背景失败：{e}")

        # 3. 叠加子类专属背景（覆盖下半部分）
        if self.lower_bg_path:
            try:
                lower_bg = Image.open(self.lower_bg_path).convert("RGB")
                lower_bg = lower_bg.resize(
                    (POSTER_SIZE[0], BG_DISPLAY_HEIGHT),
                    Image.Resampling.LANCZOS if hasattr(Image, 'Resampling') else Image.LANCZOS
                )
                canvas.paste(lower_bg, (0, BG_DISPLAY_Y))
            except Exception as e:
                print(f"⚠️  加载专属背景失败：{e}")

        return canvas

    def draw_text(self, text, pos, font, color, max_width=800):
        """
        绘制文字（支持多行自动换行，居中对齐）
        :param text: 要绘制的文字
        :param pos: (x, y) 文字中心坐标
        :param font: 字体对象
        :param color: 文字颜色
        :param max_width: 单行最大宽度
        """
        if not text or not isinstance(text, str):
            print("⚠️  无效文字，跳过绘制")
            return

        # 自动换行处理（兼容手动换行\n）
        lines = []
        raw_lines = text.split('\n')  # 先按手动换行拆分
        for raw_line in raw_lines:
            if not raw_line:
                lines.append("")
                continue
            # 按宽度拆分单行
            line = ""
            for char in raw_line:
                test_line = line + char
                if self.draw.textlength(test_line, font=font) > max_width:
                    lines.append(line)
                    line = char
                else:
                    line = test_line
            lines.append(line)

        # 居中绘制每一行（计算真实行高）
        y_offset = 0
        line_heights = []
        for line in lines:
            if not line:
                line_heights.append(10)  # 空行行间距
                continue
            bbox = self.draw.textbbox((0, 0), line, font=font)
            line_heights.append(bbox[3] - bbox[1])

        total_height = sum(line_heights) + (len(lines) - 1) * 10  # 行间距10px
        start_y = pos[1] - total_height // 2  # 垂直居中

        for idx, line in enumerate(lines):
            if not line:
                y_offset += line_heights[idx] + 10
                continue
            # 水平居中计算
            text_width = self.draw.textlength(line, font=font)
            x = pos[0] - text_width // 2
            self.draw.text((x, start_y + y_offset), line, font=font, fill=color)
            y_offset += line_heights[idx] + 10

    def draw_rounded_rect(self, xy, radius=20, fill=None, outline=None, width=1):
        """绘制圆角矩形"""
        x1, y1, x2, y2 = xy
        self.draw.rounded_rectangle([x1, y1, x2, y2], radius=radius, fill=fill, outline=outline, width=width)

    def draw_text_block(self, text, pos, font, color, max_width=800, align="center",
                        bg_color=None, padding=20, radius=16):
        """
        绘制带背景的文字块
        :param text: 文字内容
        :param pos: (x, y) 中心坐标
        :param font: 字体
        :param color: 文字颜色
        :param max_width: 最大宽度
        :param align: 对齐方式 center/left
        :param bg_color: 背景色 RGBA tuple
        :param padding: 内边距
        :param radius: 圆角半径
        """
        if not text:
            return

        # 自动换行
        lines = []
        for raw_line in text.split('\n'):
            if not raw_line:
                lines.append("")
                continue
            line = ""
            for char in raw_line:
                if self.draw.textlength(line + char, font=font) > max_width - padding * 2:
                    lines.append(line)
                    line = char
                else:
                    line = line + char
            if line:
                lines.append(line)

        # 计算尺寸
        line_heights = []
        for line in lines:
            if not line:
                line_heights.append(10)
                continue
            bbox = self.draw.textbbox((0, 0), line, font=font)
            line_heights.append(bbox[3] - bbox[1])

        total_h = sum(line_heights) + (len(lines) - 1) * 8
        start_y = pos[1] - total_h // 2

        # 绘制背景
        if bg_color:
            max_line_w = max(self.draw.textlength(l, font=font) for l in lines if l) if any(lines) else max_width
            box_w = max_line_w + padding * 2
            box_h = total_h + padding * 2
            bx1 = pos[0] - box_w // 2
            by1 = start_y - padding
            self.draw_rounded_rect([bx1, by1, bx1 + box_w, by1 + box_h],
                                   radius=radius, fill=bg_color)

        # 绘制文字
        y = start_y
        for i, line in enumerate(lines):
            if not line:
                y += line_heights[i] + 8
                continue
            if align == "center":
                tw = self.draw.textlength(line, font=font)
                x = pos[0] - tw // 2
            else:
                x = pos[0] - max_width // 2 + padding
            self.draw.text((x, y), line, font=font, fill=color)
            y += line_heights[i] + 8

    def draw_gradient_overlay(self, y_start, y_end, color1=(0,0,0,0), color2=(0,0,0,180)):
        """绘制渐变遮罩（从上到下）"""
        y_start = max(0, int(y_start))
        y_end = min(POSTER_SIZE[1], int(y_end))
        if y_end <= y_start:
            return
        steps = 30
        step_h = (y_end - y_start) / steps
        for i in range(steps):
            alpha = int(color1[3] if len(color1) > 3 else 0) + \
                    int((color2[3] if len(color2) > 3 else 255) * i / steps)
            alpha = min(alpha, 255)
            y = int(y_start + step_h * i)
            oh = max(1, int(step_h) + 1)
            overlay = Image.new('RGBA', (POSTER_SIZE[0], oh), (0, 0, 0, alpha))
            self.image.paste(overlay, (0, y), overlay)

    def draw_header(self, title, subtitle="", y=100):
        """绘制海报头部（渐变条+标题）"""
        self.draw_gradient_overlay(0, 280, (0,0,0,0), (0,0,0,220))
        self.draw_text(title, (540, y), FONT_LARGE, (255, 255, 255), max_width=900)
        if subtitle:
            self.draw_text(subtitle, (540, y + 65), FONT_SMALL, (220, 220, 220), max_width=800)

    def draw_info_card(self, text, pos, font=None, color=(255,255,255), bg_color=(0,0,0,100), max_width=800):
        """绘制信息卡片（背景+圆角）"""
        if font is None:
            font = FONT_MEDIUM
        self.draw_text_block(text, pos, font, color, max_width=max_width,
                            bg_color=bg_color, padding=18, radius=14)

    def draw_footer(self, text="农讯智绘 · 智慧农业平台", y=1850):
        """绘制底部"""
        self.draw_gradient_overlay(max(0, y - 60), POSTER_SIZE[1], (0,0,0,0), (0,0,0,200))
        self.draw_text(text, (540, y + 20), FONT_SMALL, (200, 200, 200), max_width=900)

    def save_poster(self, filename):
        """保存海报到默认目录，返回保存路径（带容错）"""
        try:
            save_path = os.path.join(POSTER_DIR, filename)
            self.image.save(save_path, "JPEG" if filename.lower().endswith(('jpg', 'jpeg')) else "PNG", quality=95)
            print(f"✅ 海报已保存至：{save_path}")
            return save_path
        except Exception as e:
            print(f"❌ 保存海报失败：{e}")
            return None


# ====================== 测试代码（单独运行时验证功能） ======================
if __name__ == '__main__':
    # 测试字体加载
    print("=== 字体加载测试 ===")
    print(f"大字体：{FONT_LARGE}")
    print(f"中字体：{FONT_MEDIUM}")
    print(f"小字体：{FONT_SMALL}")

    # 测试海报创建和文字绘制
    print("\n=== 海报创建测试 ===")
    poster = BasePoster()
    # 绘制测试文字（包含手动换行+自动换行）
    poster.draw_text(
        text="农情快讯测试海报\n这是测试文字，不会乱码，即使文字很长也会自动换行：1234567890abcdefghijklmnopqrstuvwxyz",
        pos=(540, 400),  # 画布中心
        font=FONT_MEDIUM,
        color=(255, 0, 0)  # 红色文字
    )
    # 保存测试海报
    poster.save_poster("test_poster.jpg")
    print("✅ 测试海报生成完成！")