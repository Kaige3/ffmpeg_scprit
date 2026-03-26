import os
import random
import subprocess
import shutil
from itertools import combinations

def generate_shuffled_batch(input_folder, output_folder, max_count=5, merge_num=3):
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
    
    if len(all_videos) < merge_num:
        print(f"素材不足 {merge_num} 个（当前有 {len(all_videos)} 个），无法进行 {merge_num} 合一混剪")
        return

    # 2. 分组逻辑：随机打乱所有素材，然后按 merge_num 数量顺序分组
    random.shuffle(all_videos)
    
    # 计算可以生成多少个视频
    total_possible = len(all_videos) // merge_num
    
    if total_possible == 0:
        print(f"素材不足以生成一个视频。需要 {merge_num} 个，当前只有 {len(all_videos)} 个。")
        return
        
    actual_count = min(total_possible, max_count)
    
    # 提示剩余未使用的素材
    leftover = len(all_videos) - (actual_count * merge_num)
    if leftover > 0:
        print(f"注意：将生成 {actual_count} 个视频，会有 {leftover} 个视频剩余未被使用。")
        
    print(f"开始生成，总共将生成 {actual_count} 个混剪视频...")

    for i in range(actual_count):
        # 按顺序切片获取当前组的素材
        start_idx = i * merge_num
        v_list = all_videos[start_idx : start_idx + merge_num]
        
        print(f"正在生成第 {i+1}/{actual_count} 个视频...")
        
        inputs = "".join([f'-i "{v}" ' for v in v_list])
        
        # 3. 针对“带文字素材”的专业去重滤镜
        f_list = []
        a_list = []
        
        # 记录本次使用的关键去重参数，用于生成更具描述性的文件名
        used_params = []
        
        for idx in range(merge_num):
            # --- 1. 动态缩放与位移 (0.96-0.98，留出偏移空间防止黑边) ---
            m_scale = random.uniform(0.96, 0.98)
            main_w = int(1080 * m_scale / 2) * 2 
            r_x = random.randint(-6, 6) # 随机横向位移
            r_y = random.randint(-6, 6) # 随机纵向位移

            # --- 2. 视觉指纹深度重组 (eq滤镜) ---
            # 亮度/对比度/伽马值的微量波动 (肉眼无感，数据剧变)
            bright = random.uniform(-0.015, 0.015)
            cont = random.uniform(1.0, 1.02)
            gamma = random.uniform(0.97, 1.03)
            # 随机锐化 (让画面更具质感，提升平台权重)
            sh_val = random.uniform(0.3, 0.7)
            
            # 提取原视频文件名的前几个字符（如果有的话）或者使用序号，以便于追溯
            vid_basename = os.path.basename(v_list[idx]).split('.')[0][:4]
            used_params.append(f"{vid_basename}_s{int(m_scale*100)}g{int(gamma*100)}")

            # --- 3. 滤镜链拼接 ---
            f = (
                f"[{idx}:v]split[v_main{idx}][v_bg{idx}];"
                # 背景：极速模糊 (126x224为精确9:16)，强制统一fps=30防止concat拼接失败
                f"[v_bg{idx}]scale=126:224,boxblur=5:1,scale=1080:1920,fps=30[bg_fin{idx}];"
                # 主体：缩放 + 调色 + 锐化 + 统一帧率
                f"[v_main{idx}]scale={main_w}:-2,fps=30,"
                f"eq=brightness={bright}:contrast={cont}:gamma={gamma},"
                f"unsharp=3:3:{sh_val}[main_fin{idx}];"
                # 叠加：居中并应用随机偏移 (注意末尾不要加分号，否则后续 join 会产生 ;; 导致报错)
                f"[bg_fin{idx}][main_fin{idx}]overlay=(W-w)/2+{r_x}:(H-h)/2+{r_y}[v{idx}]"
            )
            f_list.append(f)
            
            # --- 4. 声纹深度重组 (atempo) ---
            # 0.99x - 1.01x 随机变速，音调不变，但声纹波形完全改变
            a_speed = random.uniform(0.995, 1.005)
            # 注意末尾不要加分号
            a = f"[{idx}:a]atempo={a_speed},aresample=44100[a{idx}]"
            a_list.append(a)

        # 拼接优化：用 ";" 连接列表元素，确保没有多余或缺失的分号导致 FFmpeg 报错
        # 动态生成 concat 的输入标签，例如 [v0][a0][v1][a1]...
        concat_inputs = "".join([f"[v{idx}][a{idx}]" for idx in range(merge_num)])
        filter_complex = ";".join(f_list) + ";" + ";".join(a_list) + ";" + f"{concat_inputs}concat=n={merge_num}:v=1:a=1[outv][outa]"

        # 生成基于去重规则的动态文件名 (格式: remix_索引_素材组合及参数摘要.mp4)
        # 例如: remix_1_vid1_s97g101_vid2_s96g98_vid3_s98g102.mp4
        param_str = "_".join(used_params)
        output_name = os.path.join(output_folder, f"remix_{i+1}_{param_str}.mp4")

        # 进一步在输出前添加极细微的全局噪点 (1%透明度，机器可感，人眼不可感)
        # 改进：添加 -map_metadata -1 抹除文件原始元数据，添加 -bitexact 进一步减少机器指纹
        cmd = f'ffmpeg -y {inputs} -filter_complex "{filter_complex}" -map "[outv]" -map "[outa]" -map_metadata -1 -bitexact -c:v h264_nvenc -preset p1 -threads 0 -b:v 6M "{output_name}"'
        
        subprocess.run(cmd, shell=True)
        
        # --- 物理隔离：将已使用的素材移动到 used_material 文件夹 ---
        used_dir = os.path.join(input_folder, "used_material")
        if not os.path.exists(used_dir):
            os.makedirs(used_dir)
            
        for v in v_list:
            try:
                # 目标路径
                dest_path = os.path.join(used_dir, os.path.basename(v))
                # 如果目标文件夹已存在同名文件，为了防止覆盖报错，可以加个时间戳或序号，这里简单处理直接覆盖或重命名
                if os.path.exists(dest_path):
                     dest_path = os.path.join(used_dir, f"{random.randint(1000,9999)}_{os.path.basename(v)}")
                shutil.move(v, dest_path)
            except Exception as e:
                print(f"移动文件失败: {v}, 错误: {e}")

# --- 最终调用示例 ---
input_path = r"D:\workplace\FFmpeg\video_tang"  # 使用 r 前缀
output_path = r"D:\workplace\FFmpeg\output_shuffled"

# 可以通过 merge_num 参数自由控制是 3合1、4合1 还是 5合1
generate_shuffled_batch(input_path, output_path, max_count=10, merge_num=3)