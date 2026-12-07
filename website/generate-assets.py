"""Reproducible web derivatives of the supplied icon and authentic safe screenshots.

The source PNG/ICO files are not modified. Pillow is needed only to regenerate
the checked-in image assets, not to build or serve the website.
"""
from base64 import b64encode
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont

assets = Path(__file__).resolve().parents[1] / 'docs' / 'assets'
RESAMPLE = Image.Resampling.LANCZOS

with Image.open(assets / 'analytics.png') as source:
    # Authentic, labelled chart detail; no changes to the displayed values or UI.
    source.crop((278,454,1440,848)).save(assets / 'analytics-detail.png', optimize=True)

for stem in ('desktop', 'analytics', 'analytics-detail'):
    with Image.open(assets / (stem + '.png')) as image:
        image.convert('RGBA').save(assets / (stem + '.webp'), format='WEBP', lossless=True, method=6)
        small = image.resize((780, round(image.height * 780 / image.width)), RESAMPLE)
        small.save(assets / (stem + '-780.webp'), format='WEBP', lossless=True, method=6)

icon = Image.open(assets / 'icon-512.png').convert('RGBA')
icon.resize((180, 180), RESAMPLE).save(assets / 'icon-180.png')

def font(size, bold=False):
    names = [r'C:\Windows\Fonts\segoeuib.ttf' if bold else r'C:\Windows\Fonts\segoeui.ttf',
             '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if bold else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf']
    for name in names:
        if Path(name).is_file():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default(size=size)

def background(w, h):
    result = Image.new('RGB', (w, h))
    pixels = result.load()
    for y in range(h):
        for x in range(w):
            bx=math.exp(-((x-w*.75)/(w*.46))**2-((y-h*.84)/(h*.67))**2)
            vx=math.exp(-((x-w*.96)/(w*.35))**2-((y-h*.92)/(h*.55))**2)
            pixels[x,y]=(8+round(12*bx+24*vx),11+round(23*bx+8*vx),16+round(63*bx+36*vx))
    return result

# Social previews use exact OG dimensions and authentic, anonymised product media.
def make_social(lang):
    social = background(1200,630)
    d = ImageDraw.Draw(social)
    d.arc((455,280,1180,680), 190, 356, fill=(68,104,174), width=2)
    d.arc((448,274,1189,686), 313, 352, fill=(130,86,191), width=2)
    mark=icon.resize((58,58),RESAMPLE); social.paste(mark,(54,45),mark)
    d.text((127,53),'Vocanaut',font=font(36,True),fill=(242,246,252))
    localized = lang == 'ru'
    d.text((54,181),'Твоя карьера.' if localized else 'Your career.',font=font(45 if localized else 50,True),fill=(242,246,252))
    d.text((54,242),'Твоя траектория.' if localized else 'Your orbit.',font=font(43 if localized else 50,True),fill=(166,200,252))
    d.text((55,326),'AI-агент, база знаний' if localized else 'AI agent, professional knowledge',font=font(21),fill=(179,195,215))
    d.text((55,357),'и карьерная аналитика' if localized else 'and career analytics',font=font(21),fill=(179,195,215))
    d.text((55,498),'Windows 11  /  Source Available',font=font(15),fill=(160,185,215))
    with Image.open(assets/'desktop.png').convert('RGB') as shot:
        thumb=shot.resize((646,round(shot.height*646/shot.width)),RESAMPLE)
        left,top=500,146
        d.rounded_rectangle((left-2,top-30,left+thumb.width+2,top+thumb.height+2),radius=12,fill=(18,29,47),outline=(89,119,166),width=2)
        social.paste(thumb,(left,top)); d.text((left+14,top-23),'Vocanaut / Example workspace' if not localized else 'Vocanaut / Пример рабочего пространства',font=font(13),fill=(185,205,231))
    d.text((500,551),'Реальный интерфейс · пример данных' if localized else 'Authentic interface · sample workspace',font=font(14),fill=(171,192,221))
    social.save(assets/('social-preview-ru.png' if localized else 'social-preview.png'),optimize=True)

make_social('en')
make_social('ru')

# Keep old asset URLs valid, but use the original new mark and approved palette.
icon_b64=b64encode((assets/'icon-128.png').read_bytes()).decode('ascii')
(assets/'icon.svg').write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><title>Vocanaut</title><image width="128" height="128" href="data:image/png;base64,{icon_b64}"/></svg>\n',encoding='utf8')
(assets/'brand.svg').write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="260" viewBox="0 0 1000 260" role="img" aria-labelledby="title">
<title id="title">Vocanaut — Your career. Your orbit.</title><defs><linearGradient id="bg"><stop stop-color="#0F141A"/><stop offset="1" stop-color="#182344"/></linearGradient><linearGradient id="orbit"><stop stop-color="#12D9F4"/><stop offset=".5" stop-color="#3446FF"/><stop offset="1" stop-color="#842EFF"/></linearGradient></defs>
<rect width="1000" height="260" rx="24" fill="url(#bg)"/><ellipse cx="519" cy="171" rx="458" ry="70" transform="rotate(-7 519 171)" fill="none" stroke="url(#orbit)" stroke-opacity=".4"/>
<image x="56" y="54" width="152" height="152" href="data:image/png;base64,{icon_b64}"/><text x="250" y="104" font-family="Segoe UI,Arial,sans-serif" font-size="58" font-weight="700" fill="#F2F6FC">Vocanaut</text><text x="254" y="156" font-family="Segoe UI,Arial,sans-serif" font-size="30" fill="#A9C5FF">Your career. Your orbit.</text><text x="254" y="198" font-family="Segoe UI,Arial,sans-serif" font-size="18" fill="#9FAEBD">AI AGENT · KNOWLEDGE · AUTOMATION · ANALYTICS</text></svg>\n''',encoding='utf8')
print('Generated lossless WebP derivatives, original-icon web variants and 1200x630 social preview.')
