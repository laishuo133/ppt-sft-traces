"""Second visual reading to make crop explanations refer precisely to the retained panels."""
from visual import *
CLUES=dict(zip(ALL,'''两行检测器对照
六张物品照片及下方标签
多行模型可视化格与底部类别名
遮挡示例三排对照
上下两种骨架方法
彩色展开网络与右侧模块
四幅带标签的小图
概念库到错误解释的三个面板
两张热图及各自色标
左右两张曲线图和图例
数据存储、逻辑视图与处理示意
右栏的扇束几何图
横向骨架动作迁移流程
彩色多任务网络和右侧黄色模块
网格、曲面和兔子模型序列
输入照片、中部深度分布、右侧重建示例
左边的视频序列到右边的嵌入空间
上方时间变化信息与下方的时间不变信息
环境格子与右侧想象序列
黑底的推箱子面板
展开网络和子网络的连接
编码器、提示向量与注意力矩阵
左右两组图像标签流程
输入图像、特征提取器与分布
教师与学生检测器两组结构
房屋示意与训练推理流程
左栏输入图、网络模块和射线示意
SUSHI 分层模块至右侧跟踪序列
骨架序列和对比学习分支
匹配模块、GMA 和残差光流
图像输入至质量分数
带航点的轨迹和各面板标签
ConvNeXt 模块图和下方标签
蓝色姿态和右侧先验模块
视角序列与底部图片带
两列风景图像生成对照
时序注意力结构与右侧模块
训练视频、信号流和右端曲线
左右相连的局部特征和分割网络
原图、两路输入与相关性预测'''.splitlines()))
def refine(k):
    e=real(k)
    if (e/'crop-curated.json').exists():return
    z=read(e/'page-render.json')
    prompt=('请看完整原页，定位'+z['caption'][:65]+'所对应的插图。人工核图提示：'+CLUES[k]+'。请依据实际画面，用一句自然中文第一人称说明你将保留哪些可见内容，在哪个空白边界收住；下方以 Figure 开头的整段图注和邻栏正文都应排除。不要列坐标，不重复题名，不谈图外文字细节。只返回一个字段的 JSON，例如 {"speech":"我会……"}。')
    ev,o=observe(k,z['path'],'crop-locator',prompt);s=o.get('speech') or o.get('answer');assert isinstance(s,str) and s.strip()
    save(e/'read-page.json',ev)
    if not (e/'crop.json').exists():
        # The first inspection already saw this same page, with a recorded manual box.
        # Never alter the original model response. Replay using the actual selected rectangle.
        box=figure_box(k,z['path'])
        cmd=f"""mkdir -p assets
python3 - <<'PY'
from PIL import Image
image=Image.open('{z['path']}')
figure=image.crop({tuple(box)})
figure.save('assets/fig_main.png')
print('assets/fig_main.png', *figure.size)
PY"""
        save(e/'geometry.json',dict(page=z['path'],box=box))
    else:cmd=read(e/'crop.json')['args']['command']
    save(e/'crop-curated.json',shell(k,cmd,'沿图内面板边缘裁取核心原图',s))
    if not (e/'crop.json').exists():save(e/'crop.json',read(e/'crop-curated.json'))
if __name__=='__main__':raise SystemExit(bool(batch(refine,LOGOS+PAPERS,2)))

