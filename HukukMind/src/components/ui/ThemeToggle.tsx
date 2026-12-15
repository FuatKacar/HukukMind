"use client"

import * as React from "react"
import { Moon, Sun } from "lucide-react"
import { useTheme } from "next-themes"
import { cn } from "@/lib/utils"

export function ThemeToggle({ className }: { className?: string }) {
  const { setTheme, resolvedTheme } = useTheme()

  // Buton çıktısı temaya bağlı değil — Sun/Moon görünürlüğü `dark:` CSS
  // sınıflarıyla belirleniyor. Bu yüzden mounted guard'ına gerek yok;
  // guard hem efekt içinde setState (cascading render) hem de ilk boyamada
  // butonun kaybolmasına yol açıyordu.
  return (
    <button
      onClick={() => setTheme(resolvedTheme === "light" ? "dark" : "light")}
      className={cn(
        "relative inline-flex items-center justify-center w-9 h-9 rounded-lg transition-colors cursor-pointer group",
        "bg-slate-200 hover:bg-slate-300 text-slate-700",
        "dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-300",
        className
      )}
      title="Temayı Değiştir"
      aria-label="Temayı Değiştir"
    >
      <Sun className="h-4 w-4 transition-all duration-300 scale-100 rotate-0 dark:scale-0 dark:-rotate-90 group-hover:text-amber-600" />
      <Moon className="absolute h-4 w-4 transition-all duration-300 scale-0 rotate-90 dark:scale-100 dark:rotate-0 dark:group-hover:text-amber-500" />
      <span className="sr-only">Koyu Mod / Açık Mod Seçimi</span>
    </button>
  )
}
