import { ModulePlaceholder } from '@/components/shared'
import { getNavItemDetails } from '@/utils/modules'

export function M11Page() {
  const { item } = getNavItemDetails('M11')
  return (
    <ModulePlaceholder
      moduleId={item.id}
      name={item.name}
      description={item.description}
      group={'group' in item ? item.group : undefined}
    />
  )
}
