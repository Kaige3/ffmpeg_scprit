import os
import random
import subprocess
from itertools import combinations

def generate_shuffled_batch(input_folder, output_folder, max_count=5):
    # 路径标准化：处理用户输入的斜杠问题
    input_folder = os.path.abspath(input_folder)
    output_folder = os.path.abspath(output_folder)

    if not os.path.exists(input_folder):
        print(f"错误：输入文件夹不存在 -> {input_folder}")
        return

    if not os.path.exists(output_folder):
        os.makedirs(output_folder)

    # 1. 扫描所有 mp4 视频
    all_videos = [os.path.join(input_folder, f) for f in os.listdir(input_folder) if f.endswith('.mp4')]
    
    if len(all_videos) < 3:
        print(f"素材不足 3 个（当前有 {len(all_videos)} 个），无法进行三合一混剪")
        return

    # 2. 生成组合并随机抽取
    all_combinations = list(combinations(all_videos, 3))
    random.shuffle(all_combinations)
    selected_combinations = all_combinations[:max_count]

    for i, combo in enumerate(selected_combinations):
        v_list = list(combo)
        random.shuffle(v_list)
        
        output_name = os.path.join(output_folder, f"remix_{i+1}.mp4")
        inputs = "".join([f'-i "{v}" ' for v in v_list])
        
        # 3. 针对“带文字素材”的专业去重滤镜
        f_list = []
        a_list = []
        for idx in range(3):
            # --- 在 Python 层生成随机数，确保 FFmpeg 命令字符串结构简单 ---
            main_scale = random.uniform(0.88, 0.94) # 主体缩放
            main_w = int(1080 * main_scale / 2) * 2 # 确保计算后的宽度是偶数 (H264要求)
            blur_val = random.randint(30, 50)      # 模糊程度
            r_mix = random.uniform(0.99, 1.01)     # 极微小色偏
            g_mix = random.uniform(0.99, 1.01)
            gamma = random.uniform(0.95, 1.05)     # 伽马值
            
            # 音频去重随机数
            atempo = random.uniform(0.98, 1.02)    # 极微小变速
            volume = random.uniform(0.95, 1.05)    # 极微小音量变化
            
            # 在 Python 里算好偏移位置，避免 FFmpeg 解析 random 函数出错
            # 1080 * (1 - 0.9) 大约有 100 像素边距，随机偏移 15 像素以内非常安全
            rand_x_offset = random.randint(-15, 15)
            rand_y_offset = random.randint(-15, 15)

            # --- 重新构建滤镜链 ---
            # 改进：增加统一帧率(fps=30)防止合并报错，背景裁切防止非竖屏素材拉伸变形
            f = (
                f"[{idx}:v]split[v_main{idx}][v_bg{idx}];"
                f"[v_bg{idx}]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur={blur_val}:10,eq=gamma={gamma},fps=30[bg_fin{idx}];"
                f"[v_main{idx}]scale={main_w}:-2,fps=30,unsharp=3:3:0.7,colorchannelmixer=rr={r_mix}:gg={g_mix}[main_fin{idx}];"
                f"[bg_fin{idx}][main_fin{idx}]overlay=(W-w)/2+{rand_x_offset}:(H-h)/2+{rand_y_offset},"
                f"noise=alls=2:allf=t[v{idx}];"
            )
            f_list.append(f)
            
            # 音频滤镜：变速、音量调整、统一采样率以防合并失败
            a = f"[{idx}:a]atempo={atempo},volume={volume},aresample=44100[a{idx}];"
            a_list.append(a)

        filter_complex = "".join(f_list) + "".join(a_list) + f"[v0][a0][v1][a1][v2][a2]concat=n=3:v=1:a=1[outv][outa]"


        # 进一步在输出前添加极细微的全局噪点 (1%透明度，机器可感，人眼不可感)
        # 改进：添加 -map_metadata -1 抹除文件原始元数据，提升去重成功率
        cmd = f'ffmpeg -y {inputs} -filter_complex "{filter_complex}" -map "[outv]" -map "[outa]" -map_metadata -1 -c:v h264_nvenc -b:v 5M "{output_name}"'
        
        subprocess.run(cmd, shell=True)

# --- 最终调用示例 ---
input_path = r"D:\workplace\FFmpeg\video_tang"  # 使用 r 前缀
output_path = r"D:\workplace\FFmpeg\output_shuffled"

generate_shuffled_batch(input_path, output_path, max_count=10)