import { useRef, useState } from "react";
import { Button } from "../../components/ui";

/** Records audio in the browser and hands back base64 (nothing is uploaded until onDone). */
export function Recorder({
  disabled,
  onDone,
}: {
  disabled?: boolean;
  onDone: (base64: string, mime: string) => void;
}) {
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<number | null>(null);

  const start = async () => {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => chunks.push(e.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunks, { type: rec.mimeType || "audio/webm" });
        const reader = new FileReader();
        reader.onload = () => {
          const result = String(reader.result);
          onDone(result.slice(result.indexOf(",") + 1), blob.type);
        };
        reader.readAsDataURL(blob);
      };
      rec.start();
      recorder.current = rec;
      setSeconds(0);
      setRecording(true);
      timer.current = window.setInterval(() => setSeconds((s) => s + 1), 1000);
    } catch {
      setError("Não consegui usar o microfone. Permita o acesso no navegador.");
    }
  };

  const stop = () => {
    recorder.current?.stop();
    if (timer.current) window.clearInterval(timer.current);
    setRecording(false);
  };

  return (
    <div className="flex flex-wrap items-center gap-3">
      {recording ? (
        <Button variant="danger" onClick={stop}>
          ■ Parar ({Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")})
        </Button>
      ) : (
        <Button disabled={disabled} onClick={() => void start()}>
          🎙 Gravar
        </Button>
      )}
      {recording && <span className="text-sm text-rose-600">Gravando… fale o que comeu.</span>}
      {error && <span className="text-sm text-rose-600">{error}</span>}
    </div>
  );
}
