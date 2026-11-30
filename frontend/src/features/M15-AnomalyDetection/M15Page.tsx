import { ModulePlaceholder } from '@/components/shared'
import { getNavItemDetails } from '@/utils/modules'

export function M15Page() {
  const { item } = getNavItemDetails('M15')
  return (
    <ModulePlaceholder
      moduleId={item.id}
      name={item.name}
      description={item.description}
      group={'group' in item ? item.group : undefined}
    />
  )
}
