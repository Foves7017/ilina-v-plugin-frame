import { createTheme } from '@mui/material/styles'

// ============================================================
// ILINA Theme
//
// Light  → 冰蓝少女
//          白 / 冰蓝 / 天蓝 / 皇家蓝
//
// Dark   → 哥特伊莲娜
//          黑蓝 / 靛蓝 / 蓝紫 / 冷白
// ============================================================

// Light：冰蓝少女的主色
const PRIMARY_LIGHT = '#3B6FD8'

// Dark：哥特伊莲娜的主色
const PRIMARY_DARK = '#7184D6'

const theme = createTheme({
  typography: {
    fontFamily: [
      'Maple Mono NF CN',
      // 字体文件随首页发布（见 src/fonts.css），加载失败或缺字时按顺序回退
      'Noto Sans SC',
      'Microsoft YaHei',
      'system-ui',
      'sans-serif',
    ].join(',')
  },
  colorSchemes: {
    // ========================================================
    // Light — 冰蓝少女
    // ========================================================
    light: {
      palette: {
        primary: {
          main: PRIMARY_LIGHT,
        },

        secondary: {
          main: '#8CB9EE',
        },

        info: {
          main: '#38A9E8',
        },

        success: {
          main: '#4BAF8A',
        },

        warning: {
          main: '#D9A84E',
        },

        error: {
          main: '#D95C68',
        },

        background: {
          default: '#F7FAFF',
          paper: '#FFFFFF',
        },
      },
    },

    // ========================================================
    // Dark — 哥特伊莲娜
    // ========================================================
    dark: {
      palette: {
        primary: {
          main: PRIMARY_DARK,
        },

        secondary: {
          main: '#59699F',
        },

        info: {
          main: '#739AD8',
        },

        success: {
          main: '#5AA78B',
        },

        warning: {
          main: '#C7A15A',
        },

        error: {
          main: '#D65F6B',
        },

        background: {
          default: '#10111D',
          paper: '#191A2A',
        },
      },
    },
  },
})

export default theme
