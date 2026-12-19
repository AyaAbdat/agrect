/** Center square crop of a photo, scaled to at most `size` px, as JPEG (shown as a circle). */
export async function cropSquare(file: Blob, size = 512): Promise<Blob> {
  const bitmap = await createImageBitmap(file)
  const side = Math.min(bitmap.width, bitmap.height)
  const out = Math.min(size, side)
  const canvas = document.createElement("canvas")
  canvas.width = out
  canvas.height = out
  const context = canvas.getContext("2d")
  if (context === null) return file
  context.drawImage(
    bitmap,
    (bitmap.width - side) / 2,
    (bitmap.height - side) / 2,
    side,
    side,
    0,
    0,
    out,
    out,
  )
  bitmap.close()
  return await new Promise<Blob>((resolve) => {
    canvas.toBlob((blob) => resolve(blob ?? file), "image/jpeg", 0.88)
  })
}
