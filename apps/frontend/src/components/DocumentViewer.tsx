import { useState, useRef, useCallback, useEffect } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Separator } from '@/components/ui/separator'
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip'
import {
  ZoomIn,
  ZoomOut,
  RotateCw,
  Download,
  ChevronLeft,
  ChevronRight,
  Maximize2,
  Minimize2,
  Eye,
  EyeOff,
} from 'lucide-react'

export interface BoundingBox {
  id: string
  label: string
  x: number // percentage (0-100)
  y: number // percentage (0-100)
  width: number // percentage (0-100)
  height: number // percentage (0-100)
  confidence?: number
  color?: string
  fieldType?: 'course_name' | 'grade' | 'credits' | 'date' | 'institution' | 'other'
}

export interface DocumentPage {
  pageNumber: number
  imageUrl: string
  boundingBoxes?: BoundingBox[]
}

interface DocumentViewerProps {
  pages: DocumentPage[]
  title?: string
  onBoundingBoxClick?: (box: BoundingBox) => void
  selectedBoxId?: string
  showBoundingBoxes?: boolean
  className?: string
}

const fieldTypeColors: Record<string, string> = {
  course_name: 'rgba(59, 130, 246, 0.3)', // blue
  grade: 'rgba(34, 197, 94, 0.3)', // green
  credits: 'rgba(168, 85, 247, 0.3)', // purple
  date: 'rgba(249, 115, 22, 0.3)', // orange
  institution: 'rgba(236, 72, 153, 0.3)', // pink
  other: 'rgba(107, 114, 128, 0.3)', // gray
}

const fieldTypeBorderColors: Record<string, string> = {
  course_name: 'rgb(59, 130, 246)',
  grade: 'rgb(34, 197, 94)',
  credits: 'rgb(168, 85, 247)',
  date: 'rgb(249, 115, 22)',
  institution: 'rgb(236, 72, 153)',
  other: 'rgb(107, 114, 128)',
}

export function DocumentViewer({
  pages,
  title = 'Document',
  onBoundingBoxClick,
  selectedBoxId,
  showBoundingBoxes: initialShowBoxes = true,
  className = '',
}: DocumentViewerProps) {
  const [currentPage, setCurrentPage] = useState(1)
  const [zoom, setZoom] = useState(100)
  const [rotation, setRotation] = useState(0)
  const [showBoxes, setShowBoxes] = useState(initialShowBoxes)
  const [isFullscreen, setIsFullscreen] = useState(false)
  const [hoveredBox, setHoveredBox] = useState<string | null>(null)
  const containerRef = useRef<HTMLDivElement>(null)
  const imageRef = useRef<HTMLImageElement>(null)

  const currentPageData = pages[currentPage - 1]
  const boundingBoxes = currentPageData?.boundingBoxes || []

  // Handle keyboard navigation
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'ArrowLeft' && currentPage > 1) {
        setCurrentPage((p) => p - 1)
      } else if (e.key === 'ArrowRight' && currentPage < pages.length) {
        setCurrentPage((p) => p + 1)
      } else if (e.key === '+' || e.key === '=') {
        handleZoomIn()
      } else if (e.key === '-') {
        handleZoomOut()
      } else if (e.key === 'r') {
        handleRotate()
      } else if (e.key === 'b') {
        setShowBoxes((s) => !s)
      }
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [currentPage, pages.length])

  const handleZoomIn = useCallback(() => {
    setZoom((z) => Math.min(z + 25, 300))
  }, [])

  const handleZoomOut = useCallback(() => {
    setZoom((z) => Math.max(z - 25, 25))
  }, [])

  const handleRotate = useCallback(() => {
    setRotation((r) => (r + 90) % 360)
  }, [])

  const handleDownload = useCallback(() => {
    if (currentPageData?.imageUrl) {
      const link = document.createElement('a')
      link.href = currentPageData.imageUrl
      link.download = `${title}-page-${currentPage}.png`
      link.click()
    }
  }, [currentPageData, title, currentPage])

  const toggleFullscreen = useCallback(() => {
    if (!document.fullscreenElement) {
      containerRef.current?.requestFullscreen()
      setIsFullscreen(true)
    } else {
      document.exitFullscreen()
      setIsFullscreen(false)
    }
  }, [])

  const getBoxStyle = (box: BoundingBox) => {
    const isSelected = box.id === selectedBoxId
    const isHovered = box.id === hoveredBox
    const bgColor = box.color || fieldTypeColors[box.fieldType || 'other']
    const borderColor = fieldTypeBorderColors[box.fieldType || 'other']

    return {
      position: 'absolute' as const,
      left: `${box.x}%`,
      top: `${box.y}%`,
      width: `${box.width}%`,
      height: `${box.height}%`,
      backgroundColor: isSelected || isHovered ? bgColor.replace('0.3', '0.5') : bgColor,
      border: `2px ${isSelected ? 'solid' : 'dashed'} ${borderColor}`,
      borderRadius: '2px',
      cursor: 'pointer',
      transition: 'all 0.2s ease',
      zIndex: isSelected ? 20 : isHovered ? 15 : 10,
      boxShadow: isSelected ? `0 0 0 2px ${borderColor}` : 'none',
    }
  }

  if (!pages.length) {
    return (
      <Card className={className}>
        <CardContent className="flex h-64 items-center justify-center text-muted-foreground">
          No document pages available
        </CardContent>
      </Card>
    )
  }

  return (
    <Card ref={containerRef} className={`flex flex-col ${className}`}>
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between">
          <CardTitle className="text-lg">{title}</CardTitle>
          <div className="flex items-center gap-1">
            {/* Zoom controls */}
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button variant="ghost" size="icon" onClick={handleZoomOut}>
                    <ZoomOut className="h-4 w-4" />
                  </Button>
                </TooltipTrigger>
                <TooltipContent>Zoom Out (-)</TooltipContent>
              </Tooltip>
            </TooltipProvider>

            <span className="min-w-[4rem] text-center text-sm text-muted-foreground">
              {zoom}%
            </span>

            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button variant="ghost" size="icon" onClick={handleZoomIn}>
                    <ZoomIn className="h-4 w-4" />
                  </Button>
                </TooltipTrigger>
                <TooltipContent>Zoom In (+)</TooltipContent>
              </Tooltip>
            </TooltipProvider>

            <Separator orientation="vertical" className="mx-1 h-6" />

            {/* Rotate */}
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button variant="ghost" size="icon" onClick={handleRotate}>
                    <RotateCw className="h-4 w-4" />
                  </Button>
                </TooltipTrigger>
                <TooltipContent>Rotate (R)</TooltipContent>
              </Tooltip>
            </TooltipProvider>

            {/* Toggle bounding boxes */}
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button
                    variant={showBoxes ? 'default' : 'ghost'}
                    size="icon"
                    onClick={() => setShowBoxes((s) => !s)}
                  >
                    {showBoxes ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4" />}
                  </Button>
                </TooltipTrigger>
                <TooltipContent>Toggle Highlights (B)</TooltipContent>
              </Tooltip>
            </TooltipProvider>

            <Separator orientation="vertical" className="mx-1 h-6" />

            {/* Download */}
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button variant="ghost" size="icon" onClick={handleDownload}>
                    <Download className="h-4 w-4" />
                  </Button>
                </TooltipTrigger>
                <TooltipContent>Download Page</TooltipContent>
              </Tooltip>
            </TooltipProvider>

            {/* Fullscreen */}
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button variant="ghost" size="icon" onClick={toggleFullscreen}>
                    {isFullscreen ? (
                      <Minimize2 className="h-4 w-4" />
                    ) : (
                      <Maximize2 className="h-4 w-4" />
                    )}
                  </Button>
                </TooltipTrigger>
                <TooltipContent>Toggle Fullscreen</TooltipContent>
              </Tooltip>
            </TooltipProvider>
          </div>
        </div>
      </CardHeader>

      <CardContent className="flex-1 p-0">
        <ScrollArea className="h-[600px] w-full">
          <div className="flex items-center justify-center p-4">
            <div
              className="relative inline-block"
              style={{
                transform: `scale(${zoom / 100}) rotate(${rotation}deg)`,
                transformOrigin: 'center center',
                transition: 'transform 0.2s ease',
              }}
            >
              {/* Document image */}
              <img
                ref={imageRef}
                src={currentPageData.imageUrl}
                alt={`Page ${currentPage}`}
                className="max-w-full rounded shadow-lg"
                style={{ display: 'block' }}
                draggable={false}
              />

              {/* Bounding box overlays */}
              {showBoxes &&
                boundingBoxes.map((box) => (
                  <div
                    key={box.id}
                    style={getBoxStyle(box)}
                    onClick={() => onBoundingBoxClick?.(box)}
                    onMouseEnter={() => setHoveredBox(box.id)}
                    onMouseLeave={() => setHoveredBox(null)}
                  >
                    {/* Label badge on hover/select */}
                    {(hoveredBox === box.id || selectedBoxId === box.id) && (
                      <div
                        className="absolute -top-6 left-0 whitespace-nowrap rounded bg-black/80 px-1.5 py-0.5 text-xs text-white"
                        style={{ zIndex: 25 }}
                      >
                        {box.label}
                        {box.confidence !== undefined && (
                          <span className="ml-1 opacity-75">
                            ({Math.round(box.confidence * 100)}%)
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                ))}
            </div>
          </div>
        </ScrollArea>

        {/* Page navigation */}
        {pages.length > 1 && (
          <div className="flex items-center justify-center gap-4 border-t p-3">
            <Button
              variant="outline"
              size="icon"
              onClick={() => setCurrentPage((p) => p - 1)}
              disabled={currentPage <= 1}
            >
              <ChevronLeft className="h-4 w-4" />
            </Button>
            <span className="text-sm">
              Page {currentPage} of {pages.length}
            </span>
            <Button
              variant="outline"
              size="icon"
              onClick={() => setCurrentPage((p) => p + 1)}
              disabled={currentPage >= pages.length}
            >
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>
        )}
      </CardContent>

      {/* Legend */}
      {showBoxes && boundingBoxes.length > 0 && (
        <div className="border-t p-3">
          <p className="mb-2 text-xs font-medium text-muted-foreground">Field Types</p>
          <div className="flex flex-wrap gap-2">
            {Object.entries(fieldTypeBorderColors).map(([type, color]) => (
              <Badge
                key={type}
                variant="outline"
                className="text-xs"
                style={{ borderColor: color, color }}
              >
                {type.replace('_', ' ')}
              </Badge>
            ))}
          </div>
        </div>
      )}
    </Card>
  )
}

// Hook to load document pages from API
export function useDocumentPages(documentId: string) {
  const [pages, setPages] = useState<DocumentPage[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<Error | null>(null)

  useEffect(() => {
    const loadPages = async () => {
      try {
        setLoading(true)
        // In production, this would fetch from the API
        // For now, generate mock pages
        const mockPages: DocumentPage[] = [
          {
            pageNumber: 1,
            imageUrl: `/api/v1/documents/${documentId}/pages/1`,
            boundingBoxes: [
              {
                id: 'box-1',
                label: 'Course Name',
                x: 10,
                y: 15,
                width: 40,
                height: 5,
                confidence: 0.95,
                fieldType: 'course_name',
              },
              {
                id: 'box-2',
                label: 'Grade',
                x: 55,
                y: 15,
                width: 10,
                height: 5,
                confidence: 0.88,
                fieldType: 'grade',
              },
              {
                id: 'box-3',
                label: 'Credits',
                x: 70,
                y: 15,
                width: 8,
                height: 5,
                confidence: 0.92,
                fieldType: 'credits',
              },
              {
                id: 'box-4',
                label: 'Institution',
                x: 10,
                y: 5,
                width: 50,
                height: 6,
                confidence: 0.97,
                fieldType: 'institution',
              },
            ],
          },
        ]
        setPages(mockPages)
      } catch (err) {
        setError(err instanceof Error ? err : new Error('Failed to load document'))
      } finally {
        setLoading(false)
      }
    }

    if (documentId) {
      loadPages()
    }
  }, [documentId])

  return { pages, loading, error }
}
