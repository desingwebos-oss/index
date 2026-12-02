/* ============================================================================
 * NexusERP SAT - Escáner QR Dual (Cámara Trasera + Lector USB/Bluetooth HID)
 * Usa BarcodeDetector nativo con respaldo ligero jsQR bajo demanda.
 * ============================================================================ */

window.NexusQRScanner = (() => {
  let _stream = null;
  let _rafId = null;
  let _detector = null;
  let _canvas = null;
  let _ctx = null;
  let _onCodeCallback = null;
  let _lastCode = "";
  let _lastTime = 0;

  // Buffer para lector USB/Bluetooth modo teclado (ráfaga rápida + Enter)
  let _hidBuffer = "";
  let _hidLastKeyTs = 0;
  let _hidAttached = false;

  async function _ensureDetector() {
    if ("BarcodeDetector" in window) {
      if (!_detector) {
        _detector = new window.BarcodeDetector({
          formats: ["qr_code", "code_128", "ean_13"]
        });
      }
      return "native";
    }
    // Respaldo ligero cargado únicamente si el navegador no soporta BarcodeDetector (ej. Safari/Firefox)
    if (!window.jsQR) {
      await new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = "https://cdn.jsdelivr.net/npm/jsqr@1.4.0/dist/jsQR.min.js";
        script.crossOrigin = "anonymous";
        script.onload = resolve;
        script.onerror = () => reject(new Error("No se pudo cargar el decodificador QR de respaldo."));
        document.head.appendChild(script);
      });
    }
    return "jsqr";
  }

  function _emitCode(raw) {
    const clean = String(raw || "").trim();
    if (!clean) return;
    const now = Date.now();
    // Evitar lecturas duplicadas en menos de 1.8 segundos
    if (clean === _lastCode && now - _lastTime < 1800) return;
    _lastCode = clean;
    _lastTime = now;
    if (_onCodeCallback) _onCodeCallback(clean);
  }

  async function startCamera(videoEl, onCode) {
    _onCodeCallback = onCode;
    const mode = await _ensureDetector();

    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error("Este navegador no permite acceso a la cámara (requiere HTTPS o localhost).");
    }

    _stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 } },
      audio: false
    });
    videoEl.srcObject = _stream;
    await videoEl.play();

    if (!_canvas) {
      _canvas = document.createElement("canvas");
      _ctx = _canvas.getContext("2d", { willReadFrequently: true });
    }

    const scanFrame = async () => {
      if (!_stream) return;
      if (videoEl.readyState >= 2) {
        try {
          if (mode === "native") {
            const barcodes = await _detector.detect(videoEl);
            if (barcodes.length > 0) {
              _emitCode(barcodes[0].rawValue);
            }
          } else if (window.jsQR) {
            _canvas.width = videoEl.videoWidth;
            _canvas.height = videoEl.videoHeight;
            _ctx.drawImage(videoEl, 0, 0, _canvas.width, _canvas.height);
            const imgData = _ctx.getImageData(0, 0, _canvas.width, _canvas.height);
            const code = window.jsQR(imgData.data, imgData.width, imgData.height, {
              inversionAttempts: "dontInvert"
            });
            if (code?.data) {
              _emitCode(code.data);
            }
          }
        } catch (_) {
          // Ignorar errores transitorios de frame
        }
      }
      _rafId = requestAnimationFrame(scanFrame);
    };

    _rafId = requestAnimationFrame(scanFrame);
  }

  function stopCamera(videoEl) {
    if (_rafId) {
      cancelAnimationFrame(_rafId);
      _rafId = null;
    }
    if (_stream) {
      _stream.getTracks().forEach((t) => t.stop());
      _stream = null;
    }
    if (videoEl) {
      videoEl.srcObject = null;
    }
  }

  function attachUsbKeyboardScanner(isScannerViewActiveFn, onCode) {
    if (_hidAttached) return;
    _hidAttached = true;

    window.addEventListener("keydown", (ev) => {
      if (!isScannerViewActiveFn()) return;
      const activeTag = document.activeElement?.tagName;
      // Si el usuario está escribiendo en el input manual, el form submit lo maneja directo
      if (activeTag === "INPUT" || activeTag === "TEXTAREA" || activeTag === "SELECT") {
        return;
      }

      const now = performance.now();
      if (now - _hidLastKeyTs > 80) {
        _hidBuffer = "";
      }
      _hidLastKeyTs = now;

      if (ev.key === "Enter" && _hidBuffer.length >= 3) {
        ev.preventDefault();
        const code = _hidBuffer;
        _hidBuffer = "";
        onCode(code);
        return;
      }

      if (ev.key.length === 1) {
        _hidBuffer += ev.key;
      }
    });
  }

  return Object.freeze({
    startCamera,
    stopCamera,
    attachUsbKeyboardScanner
  });
})();
