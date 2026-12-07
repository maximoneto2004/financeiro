import { get } from "./http";

export interface ModuleInfo {
  key: string;
  name: string;
}

export interface Health {
  status: string;
  version: string;
  app_name: string;
  modules: ModuleInfo[];
}

export const coreApi = {
  health: () => get<Health>("/api/health"),
};
