import { useCallback, useEffect, useRef, useState } from 'react';

export interface AsyncState<T> {
  data: T | null;
  error: unknown;
  loading: boolean;
  reload: () => void;
  setData: (d: T | null) => void;
}

interface Result<T> {
  key: string | null;
  data: T | null;
  error: unknown;
}

/**
 * 비동기 조회 훅. deps(JSON 직렬화 가능한 값)가 바뀌면 다시 조회하고, 늦게 도착한 이전 응답은 버립니다.
 * 실패를 빈 값으로 바꾸지 않고 error 로 돌려줍니다. 다시 조회하는 동안 이전 data 는 유지합니다.
 */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]): AsyncState<T> {
  const [tick, setTick] = useState(0);
  const [result, setResult] = useState<Result<T>>({ key: null, data: null, error: null });
  const key = JSON.stringify([...deps, tick]);
  const fnRef = useRef(fn);

  // 최신 조회 함수를 보관 (조회 effect 보다 먼저 선언되어 먼저 실행됨)
  useEffect(() => {
    fnRef.current = fn;
  });

  useEffect(() => {
    let alive = true;
    fnRef.current().then(
      (d) => {
        if (alive) setResult({ key, data: d, error: null });
      },
      (e: unknown) => {
        if (alive) setResult({ key, data: null, error: e });
      },
    );
    return () => {
      alive = false;
    };
  }, [key]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  const setData = useCallback((d: T | null) => setResult((r) => ({ ...r, data: d })), []);

  const loading = result.key !== key;
  return {
    data: result.data,
    error: loading ? null : result.error,
    loading,
    reload,
    setData,
  };
}
