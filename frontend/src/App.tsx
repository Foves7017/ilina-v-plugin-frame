import { useQuery } from '@tanstack/react-query'
import {
  Alert,
  Box,
  Card,
  CardActionArea,
  Chip,
  CircularProgress,
  Container,
  Stack,
  Typography,
} from '@mui/material'

// 后端 GET /plugins 返回的形状，见 server.py 的 framework_plugins()
// 卡片不是写死在前端里的：哪个插件在类里声明了 entries，这里就多一张卡
interface Entry {
  plugin: string
  title: string
  description: string
  tag: string
  order: number
  path: string
}

async function fetchEntries(): Promise<Entry[]> {
  const res = await fetch('/plugins', { headers: { Accept: 'application/json' } })
  if (!res.ok) {
    throw new Error(
      res.status === 401
        ? '没有身份：这个请求没带 X-Ilina-Username'
        : `后端返回 ${res.status} ${res.statusText}`,
    )
  }
  const data: { entries?: Entry[] } = await res.json()
  return data.entries ?? []
}

export default function App() {
  const { data: entries, isPending, error } = useQuery({
    queryKey: ['plugins'],
    queryFn: fetchEntries,
  })

  return (
    <Container maxWidth="md" sx={{ py: 8 }}>
      <Stack spacing={1} sx={{ mb: 4 }}>
        <Typography variant="h4" component="h1">
          Ilina Control Center
        </Typography>
        <Typography variant="body2" color="text.secondary">
          各功能页面的入口。
        </Typography>
      </Stack>

      {isPending ? (
        <Box sx={{ display: 'flex', justifyContent: 'center', py: 6 }}>
          <CircularProgress size={28} />
        </Box>
      ) : error ? (
        <Alert severity="error">拿不到插件清单：{(error as Error).message}</Alert>
      ) : entries.length > 0 ? (
        <Box
          sx={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fill, minmax(240px, 1fr))',
            gap: 2,
          }}
        >
          {entries.map((entry) => (
            <Card key={`${entry.plugin}:${entry.path}`} variant="outlined">
              <CardActionArea
                href={entry.path}
                sx={{ height: '100%', p: 2, display: 'block' }}
              >
                <Stack spacing={1}>
                  <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
                    <Typography variant="subtitle1">{entry.title}</Typography>
                    <Chip label={entry.tag} size="small" variant="outlined" />
                  </Stack>
                  <Typography variant="body2" color="text.secondary">
                    {entry.description}
                  </Typography>
                </Stack>
              </CardActionArea>
            </Card>
          ))}
        </Box>
      ) : (
        <Alert severity="info">
          还没有插件在首页登记入口。在插件类里写
          <code> entries = [Entry(title='…', path='…')] </code>
          就会出现在这里。
        </Alert>
      )}
    </Container>
  )
}
