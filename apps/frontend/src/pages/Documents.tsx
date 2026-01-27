import { useTranslation } from 'react-i18next'
import { Upload } from 'lucide-react'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'

export function Documents() {
  const { t } = useTranslation()

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-3xl font-bold">{t('documents.title')}</h1>
        <Button>
          <Upload className="mr-2 h-4 w-4" />
          {t('documents.upload')}
        </Button>
      </div>

      {/* Upload Dropzone */}
      <Card>
        <CardContent className="pt-6">
          <div className="flex min-h-[200px] cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed border-muted-foreground/25 p-6 transition-colors hover:border-muted-foreground/50">
            <Upload className="mb-4 h-10 w-10 text-muted-foreground" />
            <p className="mb-1 text-sm font-medium">{t('documents.dropzone')}</p>
            <p className="text-xs text-muted-foreground">{t('documents.supported')}</p>
          </div>
        </CardContent>
      </Card>

      {/* Documents List */}
      <Card>
        <CardHeader>
          <CardTitle>{t('documents.title')}</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-muted-foreground">{t('common.noData')}</p>
        </CardContent>
      </Card>
    </div>
  )
}
