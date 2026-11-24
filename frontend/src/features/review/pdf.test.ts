import { describe, expect, it } from 'vitest'
import { googleEmbedUrl, slideFrameUrl, slideOpenUrl } from '@/features/review/pdf'

describe('googleEmbedUrl', () => {
    it('đổi link Google Drive sang bản preview', () => {
        const embed = 'https://drive.google.com/file/d/1AbC-xyz_9/preview'
        expect(googleEmbedUrl('https://drive.google.com/file/d/1AbC-xyz_9/view?usp=sharing')).toBe(embed)
        expect(googleEmbedUrl('https://drive.google.com/file/d/1AbC-xyz_9/edit')).toBe(embed)
        expect(googleEmbedUrl('https://drive.google.com/open?id=1AbC-xyz_9')).toBe(embed)
        expect(googleEmbedUrl('https://drive.google.com/uc?id=1AbC-xyz_9&export=download')).toBe(embed)
    })

    it('đổi link Google Slides sang bản embed', () => {
        expect(googleEmbedUrl('https://docs.google.com/presentation/d/1Xyz/edit#slide=id.p')).toBe(
            'https://docs.google.com/presentation/d/1Xyz/embed?start=false&loop=false',
        )
        expect(googleEmbedUrl('https://docs.google.com/presentation/d/e/2PACX-1v/pub?start=false')).toBe(
            'https://docs.google.com/presentation/d/e/2PACX-1v/embed?start=false&loop=false',
        )
    })

    it('không phải link Google thì trả null, giữ nguyên file PDF', () => {
        expect(googleEmbedUrl('/slides/C3.pdf')).toBeNull()
        expect(googleEmbedUrl('https://example.com/a.pdf')).toBeNull()
        expect(slideFrameUrl('/slides/C3.pdf')).toBe('/slides/C3.pdf')
        const drive = 'https://drive.google.com/file/d/abc/view'
        expect(slideOpenUrl(drive)).toBe(drive)
    })
})

describe('pdfUrl', () => {
    it('link Drive đi qua backend', async () => {
        const { pdfUrl, driveSource } = await import('@/features/review/pdf')
        expect(driveSource('https://drive.google.com/file/d/1i9UPBky7Pjvpvv_BYZvEny68XiUcicEl/view?usp=sharing')).toEqual({
            kind: 'file',
            id: '1i9UPBky7Pjvpvv_BYZvEny68XiUcicEl',
            key: null,
        })
        expect(pdfUrl('https://drive.google.com/file/d/abc123XYZ_-/view')).toBe('/api/v1/lectures/drive/file/abc123XYZ_-.pdf')
        expect(pdfUrl('https://docs.google.com/presentation/d/SLIDEID123/edit')).toBe(
            '/api/v1/lectures/drive/slides/SLIDEID123.pdf',
        )
        expect(pdfUrl('/slides/C3.pdf')).toBe('/slides/C3.pdf')
    })
})