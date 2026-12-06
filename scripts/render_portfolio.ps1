param([string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing.Common
$root = Split-Path -Parent $PSScriptRoot
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $root 'docs/portfolio/hh' }
$out = (New-Item -ItemType Directory -Path $OutputDirectory -Force).FullName
$fontFamily = 'Segoe UI'
$fg = [Drawing.ColorTranslator]::FromHtml('#EDF8F3')
$muted = [Drawing.ColorTranslator]::FromHtml('#A3BDB4')
$accent = [Drawing.ColorTranslator]::FromHtml('#82DFC0')
$panel = [Drawing.ColorTranslator]::FromHtml('#162D27')
$border = [Drawing.ColorTranslator]::FromHtml('#33574B')
function Text([Drawing.Graphics]$g,[string]$value,[float]$size,[float]$x,[float]$y,[float]$w,[float]$h,[Drawing.Color]$color,[bool]$bold=$false){
  $value=$value.Replace('\n',[Environment]::NewLine)
  $font=[Drawing.Font]::new($fontFamily,$size, $(if($bold){[Drawing.FontStyle]::Bold}else{[Drawing.FontStyle]::Regular}),[Drawing.GraphicsUnit]::Pixel)
  $brush=[Drawing.SolidBrush]::new($color)
  $format=[Drawing.StringFormat]::new()
  $format.Trimming=[Drawing.StringTrimming]::EllipsisWord
  try{$g.DrawString($value,$font,$brush,[Drawing.RectangleF]::new($x,$y,$w,$h),$format)}finally{$font.Dispose();$brush.Dispose();$format.Dispose()}
}
function Panel([Drawing.Graphics]$g,[int]$x,[int]$y,[int]$w,[int]$h){
  $rect=[Drawing.Rectangle]::new($x,$y,$w,$h)
  $brush=[Drawing.SolidBrush]::new($panel);$pen=[Drawing.Pen]::new($border,2)
  try{$g.FillRectangle($brush,$rect);$g.DrawRectangle($pen,$rect)}finally{$brush.Dispose();$pen.Dispose()}
}
function Base([string]$number,[string]$tag,[string]$title,[string]$sub){
  $bitmap=[Drawing.Bitmap]::new(1600,900)
  $g=[Drawing.Graphics]::FromImage($bitmap)
  $g.SmoothingMode=[Drawing.Drawing2D.SmoothingMode]::AntiAlias
  $g.InterpolationMode=[Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
  $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
  $brush=[Drawing.Drawing2D.LinearGradientBrush]::new([Drawing.Rectangle]::new(0,0,1600,900),[Drawing.ColorTranslator]::FromHtml('#16362E'),[Drawing.ColorTranslator]::FromHtml('#081410'),34)
  $g.FillRectangle($brush,0,0,1600,900);$brush.Dispose()
  $icon=[Drawing.Icon]::new((Join-Path $root 'desktop/CareerPilot.ico'),64,64)
  $ib=$icon.ToBitmap();$g.DrawImage($ib,68,46,56,56);$ib.Dispose();$icon.Dispose()
  Text $g 'CareerPilot' 32 140 54 360 45 $fg $true
  Text $g $tag 20 64 132 1400 30 $accent $true
  Text $g $title 55 62 174 1470 86 $fg $true
  Text $g $sub 26 64 254 1460 82 $muted
  $line=[Drawing.Pen]::new($border,2);$g.DrawLine($line,66,820,1534,820);$line.Dispose()
  Text $g 'ALEXANDER INKIN  ·  PRODUCT CREATOR & SOLUTION ARCHITECT' 19 64 840 1160 38 $muted $true
  Text $g $number 19 1460 840 86 36 $accent $true
  return @{bitmap=$bitmap;g=$g}
}
function Tile([Drawing.Graphics]$g,[int]$x,[int]$y,[int]$w,[int]$h,[string]$title,[string]$body){
  Panel $g $x $y $w $h
  Text $g $title 34 ($x+20) ($y+18) ($w-40) 75 $accent $true
  Text $g $body 25 ($x+20) ($y+100) ($w-40) ($h-112) $fg
}
function Save([hashtable]$card,[string]$name){
  $card.g.Dispose()
  try{$card.bitmap.Save((Join-Path $out $name),[Drawing.Imaging.ImageFormat]::Png)}finally{$card.bitmap.Dispose()}
}
function Screenshot([Drawing.Graphics]$g,[int]$x,[int]$y,[int]$w){
  $img=[Drawing.Image]::FromFile((Join-Path $root 'docs/assets/desktop.png'))
  try{$h=[int]($w*$img.Height/$img.Width);Panel $g ($x-2) ($y-2) ($w+4) ($h+4);$g.DrawImage($img,$x,$y,$w,$h)}finally{$img.Dispose()}
}
$c=Base '01 / 08' 'PRODUCT OVERVIEW' 'Your career. Intelligent by design.' 'Интеллектуальная платформа управления карьерой для Windows 11'
Tile $c.g 64 350 470 390 'AI Agent' 'Оценка вакансий, аргументированные решения и управляемая подготовка карьерных материалов.'
Tile $c.g 565 350 470 390 'Knowledge & RAG' 'Персональные знания, проверенные факты и языковые модели в едином контексте.'
Tile $c.g 1066 350 470 390 'Career analytics' 'Карьерная воронка, события, предложения и локальное управление результатами.'
Save $c '01-product.png'
$c=Base '02 / 08' 'DESKTOP EXPERIENCE' 'Единое рабочее пространство' 'Нативный Windows-интерфейс · фактический снимок приложения с тестовым содержимым'
Screenshot $c.g 64 340 748
Tile $c.g 850 341 686 220 'Обзор и агент' 'Профили поиска, очередь вопросов, знания, резюме и черновики.'
Tile $c.g 850 584 686 222 'Управление' 'Fluent, тёмная тема, интеграции, аналитика и прозрачные статусы.'
Save $c '02-interface.png'
$c=Base '03 / 08' 'SYSTEM ARCHITECTURE' 'Локальная модульная архитектура' 'Независимые компоненты и чёткие контракты'
Tile $c.g 64 365 430 330 'WPF · .NET' 'Нативный desktop и интерфейс пользователя'
Text $c.g '→' 50 508 490 100 65 $accent $true
Tile $c.g 580 365 430 330 'FastAPI · Python' 'Агент, оценка, интеграции, бизнес-логика и REST'
Text $c.g '→' 50 1020 490 100 65 $accent $true
Tile $c.g 1097 365 439 330 'SQLite · DPAPI' 'Локальные данные, миграции, резервные копии и хранение секретов'
Save $c '03-architecture.png'
$c=Base '04 / 08' 'AGENTIC AI' 'Управляемый AI-агент' 'От запроса пользователя к проверяемому результату'
Tile $c.g 64 350 350 375 'Контекст' 'Цель, вакансия, подтверждённые факты'
Tile $c.g 438 350 350 375 'Оценка' 'Правила, LLM и структурированные ответы'
Tile $c.g 812 350 350 375 'Проверка' 'Источники, пробелы, уточняющие вопросы'
Tile $c.g 1186 350 350 375 'Результат' 'Черновик и решение пользователя'
Save $c '04-agent.png'
$c=Base '05 / 08' 'KNOWLEDGE & RAG' 'Знания с подтверждаемым происхождением' 'Лексическое извлечение релевантных фактов и проверка ссылок на доказательства'
Tile $c.g 64 350 470 390 'Источники' 'Документы, подтверждённые факты, версии резюме.'
Tile $c.g 565 350 470 390 'Retrieval' 'Фильтрация по релевантности, видимости и происхождению.'
Tile $c.g 1066 350 470 390 'Grounded output' 'Структурированный ответ модели, ссылки на факты, вопросы вместо домыслов.'
Save $c '05-knowledge.png'
$c=Base '06 / 08' 'WORKFLOW AUTOMATION' 'От вакансии до готового черновика' 'Автоматизация подготовки при сохранении контроля внешних действий'
Tile $c.g 64 350 350 375 'Импорт' 'Явный выбор вакансий и локальный каталог'
Tile $c.g 438 350 350 375 'Приоритет' 'Профили, фильтры и анализ'
Tile $c.g 812 350 350 375 'Подготовка' 'Подбор резюме и персонализированное письмо'
Tile $c.g 1186 350 350 375 'Решение' 'Проверка и ручное внешнее действие'
Save $c '06-workflow.png'
$c=Base '07 / 08' 'CAREER ANALYTICS' 'Карьерная воронка и результаты' 'События, статусы и зарплатные сведения в едином контексте'
Tile $c.g 64 350 470 390 'Воронка' 'Отклики, просмотры, приглашения и собеседования.'
Tile $c.g 565 350 470 390 'Результаты' 'Предложения и отказы, история по версиям резюме.'
Tile $c.g 1066 350 470 390 'Зарплата' 'Доступные сведения, диапазоны и объяснимые сигналы.'
Save $c '07-analytics.png'
$c=Base '08 / 08' 'TECHNOLOGY STACK' 'Инженерный стек CareerPilot' 'Нативный desktop · AI · локальная память · интеграции'
Tile $c.g 64 350 470 390 'Desktop & Web' 'C# · WPF · .NET 10\nJavaScript · HTML · CSS\nReact · TypeScript'
Tile $c.g 565 350 470 390 'Backend & Data' 'Python 3.12 · FastAPI\nSQLAlchemy · Alembic\nSQLite · DPAPI'
Tile $c.g 1066 350 470 390 'AI & Quality' 'LLM · RAG · MCP\nPytest · Ruff · mypy\nGitHub Actions'
Save $c '08-stack.png'
# Social preview uses the same design tokens but a 2:1 canvas for repository cards.
$social=[Drawing.Bitmap]::new(1280,640)
$sg=[Drawing.Graphics]::FromImage($social);$sg.SmoothingMode=[Drawing.Drawing2D.SmoothingMode]::AntiAlias
$sg.InterpolationMode=[Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$bg=[Drawing.Drawing2D.LinearGradientBrush]::new([Drawing.Rectangle]::new(0,0,1280,640),[Drawing.ColorTranslator]::FromHtml('#16362E'),[Drawing.ColorTranslator]::FromHtml('#081410'),30)
$sg.FillRectangle($bg,0,0,1280,640);$bg.Dispose()
$icon=[Drawing.Icon]::new((Join-Path $root 'desktop/CareerPilot.ico'),64,64);$ib=$icon.ToBitmap()
$sg.DrawImage($ib,48,45,64,64);$ib.Dispose();$icon.Dispose()
Text $sg 'CareerPilot' 36 128 54 450 62 $fg $true
Text $sg 'AI-POWERED CAREER MANAGEMENT' 18 48 145 660 32 $accent $true
Text $sg 'Your career.' 55 44 202 620 78 $fg $true
Text $sg 'Intelligent by design.' 52 44 278 1180 76 $accent $true
Text $sg 'Agentic AI · Knowledge · Automation · Analytics' 24 48 390 1120 60 $muted
Text $sg 'Source Available  ·  Non-Commercial License' 22 48 535 1120 55 $fg $true
$sg.Dispose()
try{$social.Save((Join-Path $root 'docs/assets/social-preview.png'),[Drawing.Imaging.ImageFormat]::Png)}finally{$social.Dispose()}
Get-ChildItem -LiteralPath $out -Filter '*.png' | Select-Object Name,Length
