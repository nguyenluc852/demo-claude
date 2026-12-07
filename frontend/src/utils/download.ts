/**
 * Hands a file the API rendered (invoice PDF, contract `.docx`) to the browser
 * as a download, then releases the temporary object URL. The one way the CMS
 * saves a binary response.
 */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}
