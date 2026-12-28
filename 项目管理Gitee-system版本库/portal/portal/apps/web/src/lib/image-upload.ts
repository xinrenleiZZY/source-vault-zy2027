export const IMAGE_UPLOAD_LIMIT_BYTES = 2 * 1024 * 1024;

const DIMENSION_STEPS = [1024, 800, 640, 512, 384, 288, 216, 160, 120];
const QUALITY_STEPS = [0.9, 0.82, 0.74, 0.66, 0.58, 0.5];

export interface PreparedImageUpload {
  file: File;
  compressed: boolean;
  originalBytes: number;
  finalBytes: number;
}

type LoadedImage =
  | {
      source: ImageBitmap;
      width: number;
      height: number;
      release: () => void;
    }
  | {
      source: HTMLImageElement;
      width: number;
      height: number;
      release: () => void;
    };

function loadImageElement(file: File): Promise<LoadedImage> {
  return new Promise((resolve, reject) => {
    const objectUrl = URL.createObjectURL(file);
    const image = new Image();
    image.decoding = "async";
    image.onload = () => {
      resolve({
        source: image,
        width: image.naturalWidth,
        height: image.naturalHeight,
        release: () => URL.revokeObjectURL(objectUrl),
      });
    };
    image.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      reject(new Error("无法读取所选图片"));
    };
    image.src = objectUrl;
  });
}

async function loadImage(file: File): Promise<LoadedImage> {
  if (typeof createImageBitmap === "function") {
    try {
      const bitmap = await createImageBitmap(file);
      return {
        source: bitmap,
        width: bitmap.width,
        height: bitmap.height,
        release: () => bitmap.close(),
      };
    } catch {
      // Fall back to an HTMLImageElement for formats the browser can display
      // but cannot decode through createImageBitmap.
    }
  }
  return loadImageElement(file);
}

function canvasToBlob(
  canvas: HTMLCanvasElement,
  type: string,
  quality: number
): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (blob) {
          resolve(blob);
        } else {
          reject(new Error("图片压缩失败"));
        }
      },
      type,
      quality
    );
  });
}

function imageFilename(filename: string, mimeType: string): string {
  const extension =
    mimeType === "image/webp"
      ? "webp"
      : mimeType === "image/jpeg"
      ? "jpg"
      : "png";
  const stem = filename.replace(/\.[^.]+$/, "") || "image";
  return `${stem}.${extension}`;
}

async function encodeBestImage(
  image: LoadedImage,
  maxBytes: number
): Promise<{ blob: Blob; mimeType: string }> {
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d");
  if (!context) {
    throw new Error("当前浏览器不支持图片压缩");
  }

  const supportsWebP = canvas
    .toDataURL("image/webp", 0.1)
    .startsWith("data:image/webp");
  const outputType = supportsWebP ? "image/webp" : "image/jpeg";
  let best: Blob | null = null;
  const longestSide = Math.max(image.width, image.height);
  const steps = Array.from(
    new Set(DIMENSION_STEPS.map((value) => Math.min(value, longestSide)))
  );

  for (const dimension of steps) {
    const scale = Math.min(1, dimension / longestSide);
    const width = Math.max(1, Math.round(image.width * scale));
    const height = Math.max(1, Math.round(image.height * scale));
    canvas.width = width;
    canvas.height = height;
    context.clearRect(0, 0, width, height);

    if (outputType === "image/jpeg") {
      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, width, height);
    }
    context.imageSmoothingEnabled = true;
    context.imageSmoothingQuality = "high";
    context.drawImage(image.source, 0, 0, width, height);

    for (const quality of QUALITY_STEPS) {
      const blob = await canvasToBlob(canvas, outputType, quality);
      if (!best || blob.size < best.size) best = blob;
      if (blob.size <= maxBytes) {
        return { blob, mimeType: blob.type || outputType };
      }
    }
  }

  if (best && best.size <= maxBytes) {
    return { blob: best, mimeType: best.type || outputType };
  }
  throw new Error("图片自动压缩失败，请更换其他图片后重试");
}

export async function prepareImageForUpload(
  file: File,
  maxBytes = IMAGE_UPLOAD_LIMIT_BYTES
): Promise<PreparedImageUpload> {
  if (file.size <= maxBytes) {
    return {
      file,
      compressed: false,
      originalBytes: file.size,
      finalBytes: file.size,
    };
  }

  const image = await loadImage(file);
  try {
    const { blob, mimeType } = await encodeBestImage(image, maxBytes);
    const compressedFile = new File(
      [blob],
      imageFilename(file.name, mimeType),
      {
        type: mimeType,
        lastModified: file.lastModified,
      }
    );
    return {
      file: compressedFile,
      compressed: true,
      originalBytes: file.size,
      finalBytes: compressedFile.size,
    };
  } finally {
    image.release();
  }
}
