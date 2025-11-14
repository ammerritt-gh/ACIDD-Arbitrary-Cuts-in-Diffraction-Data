# Cut Feature Visual Guide

## UI Layout

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ Arby-Cut Img Reader                                          [_] [□] [X]    │
├─────────────────────────────────────────────────────────────────────────────┤
│ View                                                                        │
└─────────────────────────────────────────────────────────────────────────────┘
┌────────────────┬──────────────────────────────────────────┬────────────────┐
│                │                                          │                │
│  File Info     │        Image Display                     │    Cuts        │
│  ┌──────────┐  │  ┌────────────────────────────────────┐ │  ┌──────────┐  │
│  │ Load     │  │  │                                    │ │  │ Make Cut │  │
│  │ .img File│  │  │         ●────────────────●         │ │  └──────────┘  │
│  └──────────┘  │  │        /                  \        │ │                │
│                │  │       /                    \       │ │  Bin size:     │
│  File:         │  │      /    Yellow Boxes      \      │ │  [  1.0  ]     │
│  example.img   │  │     /      (Integration)     \     │ │                │
│                │  │    /                          \    │ │  Step size:    │
│  Shape:        │  │   ●─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─●   │ │  [  1.0  ]     │
│  512 x 512     │  │   Red Markers & Dashed Line       │ │                │
│                │  │                                    │ │  Cut Profile   │
│  Stats:        │  │                                    │ │  ┌──────────┐  │
│  min: 0.0      │  │                                    │ │  │    /\    │  │
│  max: 1000.0   │  │                                    │ │  │   /  \   │  │
│  mean: 45.2    │  └────────────────────────────────────┘ │  │  /    \  │  │
│                │  Cursor: x=100, y=150 | H=1.2, K=0.8   │  │ /      \ │  │
│                │  L=0.0 | value=123.4                   │  └──────────┘  │
├────────────────┴──────────────────────────────────────────┴────────────────┤
│                        View Controls                                        │
│  Intensity: Min [====●────] Max [────────●]  Scale: ○ Linear ● Log         │
│  Zoom: [-] 100% [+] [Reset]                                                │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Cut Geometry

### Cut Line with Integration Boxes

```
Image Space:
                                    
     ● Marker 1 (x1, y1)           
     │                              
     │  ┌──┐  Step Size →          
     │  │  │  (parallel to line)    
     ↓  └──┘                        
    ┌──┐                            
    │  │  ← Bin Size                
    └──┘    (perpendicular)         
   ┌──┐                             
   │  │                             
   └──┘                             
  ┌──┐                              
  │  │    Each box integrates       
  └──┘    all pixels inside         
 ┌──┐                               
 │  │                               
 └──┘                               
● Marker 2 (x2, y2)                 
```

### Integration Box Detail

```
For a single integration box:

    ┌─────────────────────┐
    │  Bin Size (width)   │  ← Perpendicular to cut line
    │                     │
    │    ┌───────┐        │
    │    │ Pixel │        │  Each pixel partially or
    │    │  1,1  │        │  fully inside the box
    │    └───────┘        │  contributes proportionally
    │ ┌────────┬────────┐ │
    │ │ Pixel  │ Pixel  │ │
    │ │  2,1   │  2,2   │ │  5×5 sub-pixel sampling
    │ └────────┴────────┘ │  determines coverage
    │                     │
    │   Step Size (len)   │  ← Parallel to cut line
    └─────────────────────┘
```

## Partial Pixel Coverage

### How Coverage is Calculated

```
Example: Pixel with 60% coverage

Pixel boundary:
┌─────────────┐
│ ● ● ● ○ ○   │  ● = Sample inside box (counts)
│ ● ● ● ○ ○   │  ○ = Sample outside box (doesn't count)
│ ● ● ● ○ ○   │
│ ● ● ● ○ ○   │  Coverage = 15/25 = 0.60 = 60%
│ ● ● ● ○ ○   │
└─────────────┘  Contribution = pixel_value × 0.60

5×5 grid = 25 samples per pixel
This example: 15 inside / 25 total = 60% coverage
```

## Cut Profile Plot

```
Integrated Intensity vs Bin Number

  Intensity
     ^
1000 │                    ●
     │                   ╱ ╲
 800 │                  ╱   ╲
     │                 ╱     ╲
 600 │                ╱       ╲
     │               ╱         ╲
 400 │              ●           ●
     │             ╱             ╲
 200 │            ╱               ╲
     │    ──●────●─────────────────●───────
   0 └────────────────────────────────────────> Bin #
     0    5    10   15   20   25   30   35

Each point represents integrated intensity
over one rectangular integration box
```

## Workflow Diagram

```
┌─────────────────┐
│ 1. Load Image   │
└────────┬────────┘
         │
         ↓
┌─────────────────┐
│ 2. Click        │
│  "Make Cut"     │
└────────┬────────┘
         │
         ↓
┌─────────────────┐
│ 3. Place        │
│  Marker 1       │
│  (click)        │
└────────┬────────┘
         │
         ↓
┌─────────────────┐
│ 4. Place        │
│  Marker 2       │
│  (click)        │
└────────┬────────┘
         │
         ↓
┌─────────────────┐
│ 5. Cut Created! │
│  - Line drawn   │
│  - Boxes shown  │
│  - Profile plot │
└────────┬────────┘
         │
         ↓
┌─────────────────┐     ┌─────────────────┐
│ 6a. Drag        │  or │ 6b. Adjust      │
│  Markers        │     │  Parameters     │
└────────┬────────┘     └────────┬────────┘
         │                       │
         └───────────┬───────────┘
                     │
                     ↓
         ┌─────────────────┐
         │ Profile Updates │
         │  Automatically  │
         └─────────────────┘
```

## Key Visual Elements

1. **Red Circular Markers** (●)
   - Size: 15 pixels diameter
   - Color: Red with 120 alpha transparency
   - Draggable after placement

2. **Red Dashed Line** (─ ─ ─)
   - Connects the two markers
   - Color: Red
   - Style: Dashed

3. **Yellow Dotted Boxes** (□ · · □)
   - Show integration regions
   - Color: Yellow
   - Style: Dotted outline
   - Limited to 50 visible boxes for performance

4. **Cut Profile Plot**
   - Red line with circular markers
   - X-axis: Bin number (0, 1, 2, ...)
   - Y-axis: Integrated intensity

## Coordinate Systems

```
┌────────────────────────────────────┐
│ Scene Coordinates (Qt)             │
│   - Screen pixels                  │
│   - Used for mouse events          │
└──────────────┬─────────────────────┘
               │ Transformation
               ↓
┌────────────────────────────────────┐
│ View Coordinates (PyQtGraph)       │
│   - Scaled/zoomed view space       │
│   - Used for markers               │
└──────────────┬─────────────────────┘
               │ Mapping
               ↓
┌────────────────────────────────────┐
│ Data Coordinates (Image)           │
│   - Actual image pixels (x, y)     │
│   - Used for calculations          │
└────────────────────────────────────┘
```
