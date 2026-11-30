import { ModulePlaceholder } from '@/components/shared'
import { getNavItemDetails } from '@/utils/modules'

export function M13Page() {
  const { item } = getNavItemDetails('M13')
  return (
    <ModulePlaceholder
      moduleId={item.id}
      name={item.name}
      description={item.description}
      group={'group' in item ? item.group : undefined}
    />
  )
}
