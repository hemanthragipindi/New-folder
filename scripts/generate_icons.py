"""Generate native Windows and Tauri icon assets for HEVIKA AI based on the HP monogram."""

import os
from PIL import Image, ImageDraw, ImageFont


def create_hp_icon(size: int = 512) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    margin = int(size * 0.08)
    radius = int(size * 0.22)
    box = [margin, margin, size - margin, size - margin]

    # Dark cybernetic gradient background
    draw.rounded_rectangle(box, radius=radius, fill=(7, 9, 14, 255), outline=(0, 240, 255, 180), width=max(2, int(size * 0.025)))

    # Inner glow border
    inner_box = [margin + int(size * 0.02), margin + int(size * 0.02), size - margin - int(size * 0.02), size - margin - int(size * 0.02)]
    draw.rounded_rectangle(inner_box, radius=radius - int(size * 0.02), outline=(14, 165, 233, 80), width=max(1, int(size * 0.015)))

    # Draw HP monogram letters
    # Draw stylized H and P bars with cybernetic cyan coloring
    center_x = size // 2
    center_y = size // 2

    # Draw H (Left upright, horizontal bar, right upright)
    h_x = center_x - int(size * 0.22)
    h_w = int(size * 0.075)
    top_y = center_y - int(size * 0.24)
    bot_y = center_y + int(size * 0.24)
    mid_y = center_y - int(size * 0.02)
    bar_h = int(size * 0.065)

    # Left upright
    draw.rounded_rectangle([h_x, top_y, h_x + h_w, bot_y], radius=max(2, int(size*0.02)), fill=(0, 240, 255, 255))
    # Right upright
    h_rx = h_x + int(size * 0.17)
    draw.rounded_rectangle([h_rx, top_y, h_rx + h_w, bot_y], radius=max(2, int(size*0.02)), fill=(56, 189, 248, 255))
    # Crossbar
    draw.rounded_rectangle([h_x, mid_y, h_rx + h_w, mid_y + bar_h], radius=max(1, int(size*0.015)), fill=(14, 165, 233, 255))

    # Draw P (Upright and loop)
    p_x = center_x + int(size * 0.08)
    p_w = int(size * 0.075)
    # Upright
    draw.rounded_rectangle([p_x, top_y, p_x + p_w, bot_y], radius=max(2, int(size*0.02)), fill=(0, 240, 255, 255))
    # Loop outer
    loop_r = int(size * 0.14)
    draw.rounded_rectangle([p_x, top_y, p_x + loop_r * 2, top_y + loop_r * 2], radius=max(4, int(size*0.04)), fill=(56, 189, 248, 255))
    # Loop inner cutout
    inner_cutout = [p_x + p_w, top_y + bar_h, p_x + loop_r * 2 - int(size * 0.06), top_y + loop_r * 2 - bar_h]
    draw.rounded_rectangle(inner_cutout, radius=max(2, int(size*0.02)), fill=(7, 9, 14, 255))

    # Corner cybernetic dots
    dot_r = max(2, int(size * 0.02))
    draw.ellipse([margin + int(size*0.08), margin + int(size*0.08), margin + int(size*0.08) + dot_r*2, margin + int(size*0.08) + dot_r*2], fill=(0, 240, 255, 200))
    draw.ellipse([size - margin - int(size*0.12), size - margin - int(size*0.12), size - margin - int(size*0.12) + dot_r*2, size - margin - int(size*0.12) + dot_r*2], fill=(14, 165, 233, 200))

    return img


def main():
    icons_dir = os.path.join(os.path.dirname(__file__), "..", "frontend", "src-tauri", "icons")
    os.makedirs(icons_dir, exist_ok=True)

    base_icon = create_hp_icon(512)

    # Generate required sizes
    sizes = {
        "32x32.png": 32,
        "128x128.png": 128,
        "128x128@2x.png": 256,
        "icon.png": 512,
    }

    for name, s in sizes.items():
        resized = base_icon.resize((s, s), Image.Resampling.LANCZOS)
        out_path = os.path.join(icons_dir, name)
        resized.save(out_path, format="PNG")
        print(f"Generated {out_path} ({s}x{s})")

    # Generate multi-res Windows ICO
    ico_sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    ico_path = os.path.join(icons_dir, "icon.ico")
    base_icon.save(ico_path, format="ICO", sizes=ico_sizes)
    print(f"Generated {ico_path} with {len(ico_sizes)} icon resolutions.")


if __name__ == "__main__":
    main()
