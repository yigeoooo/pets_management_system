import { env } from "./api/environment";

App({
  onLaunch() {
    if (env.cloudEnv) wx.cloud.init({ env: env.cloudEnv });
  },
});
