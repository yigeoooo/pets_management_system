declare const MINIPROGRAM_ENV: {
  local: boolean;
  origin: string;
  cloudEnv: string;
  service: string;
};

export const env = MINIPROGRAM_ENV;
