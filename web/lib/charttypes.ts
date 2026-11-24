/** 视图模型类型：由后端 api/viewmodel.py 产出，前端只负责画。 */
export interface ZiweiStar {
  name: string;
  mutagen: string; // 禄 / 权 / 科 / 忌 / ""
}

export interface ZiweiCell {
  row: number;
  col: number;
  palace: string;
  stem: string;
  branch: string;
  major: ZiweiStar[];
  minor: ZiweiStar[];
  decadal: number[];
  is_body: boolean;
  is_soul: boolean;
  sanfang: boolean;
}

export interface ZiweiView {
  cells: ZiweiCell[];
  center: {
    soul_branch: string;
    body_branch: string;
    five_elements: string;
    soul_palace_ganzhi: string;
    ziwei_branch: string;
    tianfu_branch: string;
    sihua: Record<string, string>;
  };
}

export interface AstroPlanet {
  name: string;
  lon: number;
  sign: string;
  deg: number;
  house: number | null;
  retrograde: boolean;
}

export interface AstroView {
  angles: Record<string, { sign: string; deg: number; lon: number }>;
  cusps: { house: number; lon: number; sign: string }[];
  planets: AstroPlanet[];
  aspects: { a: string; b: string; type: string; angle: number; orb: number }[];
}

export interface BaziPillar {
  label: string;
  ganzhi: string;
  gan: string;
  zhi: string;
  gan_wuxing: string;
  zhi_wuxing: string;
  shishen: string;
  hide: string[];
  nayin: string;
}

export interface BaziView {
  pillars: BaziPillar[];
  missing_hour: boolean;
  strength: string;
  pattern: string;
  yongshen: Record<string, unknown>;
  dayun: { ganzhi: string; start_age: number | null; range: number[] }[];
  dayun_direction: string;
}

export interface ChartOut {
  kind: string;
  summary: string;
  chart: Record<string, unknown>;
  view: ZiweiView | AstroView | BaziView | null;
}
