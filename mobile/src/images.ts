/* Riduce le foto. Ridisegnarle su una tela toglie anche i metadati, posizione GPS compresa. */

const LARGE = 2400;
const THUMB = 480;

async function decode(file: Blob): Promise<ImageBitmap> {
  try {
    return await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    try {
      return await createImageBitmap(file);
    } catch {
      throw new Error("Questa immagine non si può leggere. Usa una foto JPEG o PNG.");
    }
  }
}

function resize(bitmap: ImageBitmap, max: number, quality: number): Promise<Blob> {
  const scale = Math.min(1, max / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(bitmap.width * scale));
  canvas.height = Math.max(1, Math.round(bitmap.height * scale));
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Impossibile preparare l'immagine.");
  context.fillStyle = "#fff";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) =>
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("Memoria insufficiente per questa foto."))),
      "image/jpeg",
      quality,
    ),
  );
}

export async function prepare(file: Blob): Promise<{ large: Blob; thumb: Blob }> {
  const bitmap = await decode(file);
  try {
    return { large: await resize(bitmap, LARGE, 0.85), thumb: await resize(bitmap, THUMB, 0.8) };
  } finally {
    bitmap.close();
  }
}

export async function thumbnail(file: Blob): Promise<Blob> {
  const bitmap = await decode(file);
  try {
    return await resize(bitmap, THUMB, 0.8);
  } finally {
    bitmap.close();
  }
}
