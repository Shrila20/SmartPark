import { createContext, useContext } from 'react';
import { api, usePoll } from './api.js';

const Ctx = createContext({ data: null, error: null });

export function StatusProvider({ children }) {
  const poll = usePoll(api.status, 1000);
  return <Ctx.Provider value={poll}>{children}</Ctx.Provider>;
}

export const useStatus = () => useContext(Ctx);
