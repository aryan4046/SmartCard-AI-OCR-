import React, { useEffect, useRef, useState } from 'react';
import { Camera, CheckCircle2, RefreshCw, RotateCcw, X } from 'lucide-react';

interface CameraScannerProps {
  side: 'front' | 'back';
  file: File | null;
  previewUrl: string | null;
  onCapture: (file: File) => void;
  onClear: () => void;
}

export const CameraScanner: React.FC<CameraScannerProps> = ({
  side,
  file,
  previewUrl,
  onCapture,
  onClear,
}) => {
  const [cameraOpen, setCameraOpen] = useState(false);
  const [facingMode, setFacingMode] = useState<'environment' | 'user'>('environment');
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [cardReady, setCardReady] = useState(false);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const guideRef = useRef<HTMLDivElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const nativeCameraInputRef = useRef<HTMLInputElement | null>(null);
  const galleryInputRef = useRef<HTMLInputElement | null>(null);

  const stopCamera = () => {
    setCardReady(false);
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraOpen(false);
  };

  const canUseLiveCamera = () => {
    return (
      typeof navigator !== 'undefined' &&
      !!navigator.mediaDevices &&
      typeof navigator.mediaDevices.getUserMedia === 'function' &&
      window.isSecureContext
    );
  };

  const startCamera = async (mode: 'environment' | 'user' = facingMode) => {
    setCameraError(null);
    if (!canUseLiveCamera()) {
      nativeCameraInputRef.current?.click();
      return;
    }
    try {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
      }
      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: mode },
            width: { ideal: 1280 },
            height: { ideal: 720 },
          },
          audio: false,
        });
      } catch {
        // Fallback with minimal constraints for older/strict mobile browsers
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: mode },
          audio: false,
        });
      }
      streamRef.current = stream;
      setCardReady(false);
      setCameraOpen(true);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Camera permission denied';
      setCameraError(
        `Could not start live camera (${msg}). Allow camera permission for this site (make sure you use https://) or tap below to use your phone camera.`
      );
    }
  };

  // Attach MediaStream reliably AFTER React mounts the full-screen <video> element (fixes iOS Safari black screen!)
  useEffect(() => {
    if (!cameraOpen || !streamRef.current) return;
    const video = videoRef.current;
    if (!video) return;

    video.srcObject = streamRef.current;
    video.setAttribute('playsinline', 'true');
    video.setAttribute('webkit-playsinline', 'true');
    video.muted = true;

    const onReady = () => setCardReady(true);
    video.addEventListener('loadedmetadata', onReady);
    video.addEventListener('canplay', onReady);

    video
      .play()
      .then(() => setCardReady(true))
      .catch(() => setCardReady(true));

    return () => {
      video.removeEventListener('loadedmetadata', onReady);
      video.removeEventListener('canplay', onReady);
    };
  }, [cameraOpen, facingMode]);

  // Lock body scroll while full-screen camera is open
  useEffect(() => {
    if (!cameraOpen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = prev;
    };
  }, [cameraOpen]);

  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
      }
    };
  }, []);

  const handleFlipCamera = () => {
    const next = facingMode === 'environment' ? 'user' : 'environment';
    setFacingMode(next);
    startCamera(next);
  };

  /**
   * Pixel-exact WhatsApp-style crop:
   * Maps the visible `guideRef` box rectangle onto the true `videoWidth × videoHeight`
   * coordinate space accounting for CSS `object-cover` scaling/cropping on portrait & landscape phones.
   * Captures ONLY what is strictly inside the corner-bracket box — zero upper/lower table!
   */
  const handleSnap = () => {
    const video = videoRef.current;
    const guide = guideRef.current;
    if (!video || !guide || !video.videoWidth || !video.videoHeight) return;

    const vRect = video.getBoundingClientRect();
    const gRect = guide.getBoundingClientRect();

    const vw = video.videoWidth;
    const vh = video.videoHeight;
    const videoAspect = vw / vh;
    const elemAspect = vRect.width / vRect.height;

    // Determine rendered video size & offset under CSS `object-cover`
    let renderW: number;
    let renderH: number;
    let offsetX = 0;
    let offsetY = 0;
    if (videoAspect > elemAspect) {
      // Video is wider than element: cropped horizontally
      renderH = vRect.height;
      renderW = renderH * videoAspect;
      offsetX = (renderW - vRect.width) / 2;
    } else {
      // Video is taller than element: cropped vertically
      renderW = vRect.width;
      renderH = renderW / videoAspect;
      offsetY = (renderH - vRect.height) / 2;
    }

    const scaleX = vw / renderW;
    const scaleY = vh / renderH;

    // Guide rectangle relative to rendered video coordinates -> source pixel coordinates
    const sx = Math.max(0, Math.round((gRect.left - vRect.left + offsetX) * scaleX));
    const sy = Math.max(0, Math.round((gRect.top - vRect.top + offsetY) * scaleY));
    const sw = Math.min(vw - sx, Math.round(gRect.width * scaleX));
    const sh = Math.min(vh - sy, Math.round(gRect.height * scaleY));

    if (sw < 50 || sh < 50) return;

    const canvas = document.createElement('canvas');
    canvas.width = sw;
    canvas.height = sh;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(video, sx, sy, sw, sh, 0, 0, sw, sh);

    canvas.toBlob(
      (blob) => {
        if (blob) {
          const captured = new File([blob], `card_${side}_${Date.now()}.jpg`, { type: 'image/jpeg' });
          onCapture(captured);
          stopCamera();
        }
      },
      'image/jpeg',
      0.95
    );
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const chosen = e.target.files?.[0];
    if (chosen) {
      onCapture(chosen);
    }
    e.target.value = '';
  };

  const title = side === 'front' ? 'Front Side' : 'Back Side (Optional)';
  const subtitle =
    side === 'front'
      ? 'Name, title, company, phone & email'
      : 'Address, GSTIN, services & social links';

  return (
    <>
      <div className="flex flex-col rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
              {title}
              {file && (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                  <CheckCircle2 className="h-3 w-3" /> Captured
                </span>
              )}
            </h3>
            <p className="text-xs text-slate-500">{subtitle}</p>
          </div>
          {file && (
            <button
              type="button"
              onClick={onClear}
              className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-slate-500 hover:bg-slate-100 hover:text-red-600"
            >
              <RotateCcw className="h-3.5 w-3.5" /> Clear
            </button>
          )}
        </div>

        {previewUrl ? (
          <div className="relative overflow-hidden rounded-xl border border-slate-200 bg-slate-900">
            <img
              src={previewUrl}
              alt={`${side} of visiting card`}
              className="aspect-[1.6/1] w-full object-contain"
            />
            <button
              type="button"
              onClick={() => startCamera(facingMode)}
              className="absolute bottom-2.5 right-2.5 inline-flex items-center gap-1.5 rounded-full bg-black/75 px-3.5 py-2 text-xs font-semibold text-white backdrop-blur hover:bg-black"
            >
              <Camera className="h-3.5 w-3.5" /> Rescan
            </button>
          </div>
        ) : (
          <div className="flex aspect-[1.6/1] flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-200 bg-slate-50/70 p-4 text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-blue-50 text-blue-600">
              <Camera className="h-6 w-6" />
            </div>
            <p className="text-xs font-medium text-slate-600">
              Opens full-screen scanner — captures only the card
            </p>
            <button
              type="button"
              onClick={() => startCamera(facingMode)}
              className="mt-4 inline-flex min-h-[44px] w-full max-w-[220px] items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 py-2.5 text-sm font-bold text-white shadow-sm transition hover:bg-blue-700 active:scale-[0.98]"
            >
              <Camera className="h-4 w-4" /> Scan {side === 'front' ? 'Front' : 'Back'} Side
            </button>
            <button
              type="button"
              onClick={() => galleryInputRef.current?.click()}
              className="mt-2 text-[11px] font-medium text-slate-400 underline-offset-2 hover:text-slate-600 hover:underline"
            >
              or select existing photo
            </button>
          </div>
        )}

        {cameraError && (
          <div className="mt-2 space-y-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800 ring-1 ring-amber-200">
            <p>{cameraError}</p>
            <button
              type="button"
              onClick={() => nativeCameraInputRef.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-700"
            >
              <Camera className="h-3.5 w-3.5" /> Open Phone Camera App
            </button>
          </div>
        )}

        <input
          ref={nativeCameraInputRef}
          type="file"
          accept="image/*"
          capture="environment"
          onChange={handleFileChange}
          className="hidden"
        />
        <input
          ref={galleryInputRef}
          type="file"
          accept="image/*"
          onChange={handleFileChange}
          className="hidden"
        />
      </div>

      {/* FULL-SCREEN WHATSAPP-STYLE DOCUMENT SCANNER OVERLAY */}
      {cameraOpen && (
        <div className="fixed inset-0 z-[100] flex flex-col bg-black">
          {/* Live full-screen camera feed */}
          <video
            ref={videoRef}
            autoPlay
            playsInline
            muted
            className="absolute inset-0 h-full w-full object-cover"
          />

          {/* Top Bar */}
          <div className="pt-safe relative z-10 flex items-center justify-between bg-gradient-to-b from-black/70 to-transparent px-4 pb-6">
            <button
              type="button"
              onClick={stopCamera}
              className="flex h-11 w-11 items-center justify-center rounded-full bg-black/40 text-white backdrop-blur active:scale-95"
              aria-label="Close scanner"
            >
              <X className="h-6 w-6" />
            </button>
            <div className="text-center">
              <p className="text-sm font-bold text-white">
                Scan {side === 'front' ? 'Front Side' : 'Back Side'}
              </p>
              <p className="text-[11px] text-white/80">Fit card inside the corners</p>
            </div>
            <button
              type="button"
              onClick={handleFlipCamera}
              className="flex h-11 w-11 items-center justify-center rounded-full bg-black/40 text-white backdrop-blur active:scale-95"
              aria-label="Switch camera"
            >
              <RefreshCw className="h-5 w-5" />
            </button>
          </div>

          {/* Center Card Frame Guide (exact crop region — everything outside is darkened) */}
          <div className="pointer-events-none relative z-10 flex flex-1 items-center justify-center px-5">
            <div
              ref={guideRef}
              className="relative aspect-[1.6/1] w-full max-w-[520px] rounded-2xl shadow-[0_0_0_9999px_rgba(0,0,0,0.62)]"
            >
              {/* WhatsApp-style crisp corner brackets */}
              <span className="absolute -left-0.5 -top-0.5 h-9 w-9 rounded-tl-2xl border-l-4 border-t-4 border-emerald-400" />
              <span className="absolute -right-0.5 -top-0.5 h-9 w-9 rounded-tr-2xl border-r-4 border-t-4 border-emerald-400" />
              <span className="absolute -bottom-0.5 -left-0.5 h-9 w-9 rounded-bl-2xl border-b-4 border-l-4 border-emerald-400" />
              <span className="absolute -bottom-0.5 -right-0.5 h-9 w-9 rounded-br-2xl border-b-4 border-r-4 border-emerald-400" />
            </div>
          </div>

          {/* Bottom Shutter Bar (clean — never overlaps the card!) */}
          <div className="pb-safe relative z-10 flex flex-col items-center gap-3 bg-gradient-to-t from-black/80 to-transparent px-6 pt-6">
            <p className="text-xs font-medium text-white/85">
              Only the area inside the green corners will be saved
            </p>
            <button
              type="button"
              onClick={handleSnap}
              disabled={!cardReady}
              className="flex h-[74px] w-[74px] items-center justify-center rounded-full border-4 border-white bg-white/20 p-1 shadow-xl backdrop-blur transition active:scale-90 disabled:opacity-50"
              aria-label="Capture card"
            >
              <span className="h-full w-full rounded-full bg-white" />
            </button>
          </div>
        </div>
      )}
    </>
  );
};
